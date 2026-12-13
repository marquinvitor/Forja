"""Orquestração do pipeline: geração -> validação -> auditoria -> autocorreção."""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any, Callable

from forja.config import ForjaSettings, load_settings
from forja.llm.cost_tracker import CostTrackerCallback
from forja.llm.factory import AgentBundle, LLMFactory, call_llm, safe_kickoff
from forja.models import (
    ReadmeLintResult,
    RunReport,
    SkeletonCheckResult,
    ValidationResult,
)
from forja.repository import prepare_context
from forja.storage import load_question, save_question
from forja.topics import load_topics_raw
from forja.validation.kotlin_runner import (
    compile_and_run,
    compile_kotlin,
    format_validation_report,
)
from forja.validation.parser import (
    extract_block,
    extract_code,
    extract_readme_tests,
)
from forja.validation.readme_lint import lint_readme
from forja.validation.skeleton import (
    check_skeleton_compliance,
    has_domain_println,
    preserve_shell_main,
)

logger = logging.getLogger(__name__)


class ForjaPipeline:
    """Pipeline modular de geração, validação offline e ciclo de auditoria/autocorreção."""

    def __init__(
        self,
        settings: ForjaSettings | None = None,
        *,
        factory: LLMFactory | None = None,
        verbose: bool = False,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.settings = settings or load_settings()
        self.factory = factory or LLMFactory(self.settings)
        self.verbose = verbose
        self.on_event = on_event

    def _emit(self, stage: str, message: str, **extra: Any) -> None:
        if self.on_event is not None:
            try:
                self.on_event({"stage": stage, "message": message, **extra})
            except Exception:  # noqa: BLE001
                pass

    def _run_audit_and_fix_cycle(
        self,
        *,
        agents: AgentBundle,
        readme_current: str,
        shell_current: str,
        description: str,
        topics_text: str,
        examples: str,
    ) -> tuple[bool, bool, int, str, str, str, str, SkeletonCheckResult | None, ReadmeLintResult | None]:
        """Executa o ciclo:
        1. Validação estática do esqueleto (`shell.kt`) + lint do `README.md`.
        2. Compilação fail-fast de `shell.kt` com `kotlinc`.
        3. Implementação da solução pelo Auditor + preservação de `fun main` + checagem de `println`.
        4. Compilação e execução de `main.kt` contra todos os `#TEST_CASE`.
        5. Se falhar após `shell.kt` compilar, tenta 1 autorreparo do Auditor antes de acionar o Especialista.
        6. Caso persista, envia diagnóstico + gabarito numerado ao Especialista para correção.
        """
        from crewai import Crew, Process

        approved = False
        pass_at_1 = False
        attempts_used = 0
        solution_current = ""
        diagnostic = ""
        last_skeleton: SkeletonCheckResult | None = None
        last_readme_lint: ReadmeLintResult | None = None

        max_attempts = self.settings.max_attempts

        for attempt in range(1, max_attempts + 1):
            attempts_used = attempt
            logger.info("=== Auditoria técnica — tentativa %d/%d ===", attempt, max_attempts)
            self._emit(
                "validating",
                f"Auditoria técnica — tentativa {attempt} de {max_attempts}: checando README e esqueleto.",
                attempt=attempt,
                max_attempts=max_attempts,
            )

            # 1. Validação estrutural do README e estática do esqueleto (sem gastar tokens)
            last_readme_lint = lint_readme(readme_current, min_tests=self.settings.min_test_cases)
            last_skeleton = check_skeleton_compliance(shell_current)

            precheck_errors: list[str] = []
            if not last_skeleton.valid:
                precheck_errors.append(last_skeleton.message)
            if not last_readme_lint.valid:
                precheck_errors.append(
                    "Problemas estruturais no README.md:\n"
                    + "\n".join(f"  * {issue}" for issue in last_readme_lint.issues)
                )

            if precheck_errors:
                diagnostic = "\n\n".join(precheck_errors)
                solution_current = ""
            else:
                # 2. Compilação fail-fast de shell.kt antes de acionar o Auditor
                self._emit(
                    "compiling_shell",
                    f"Tentativa {attempt}/{max_attempts}: compilando shell.kt com kotlinc...",
                    attempt=attempt,
                    max_attempts=max_attempts,
                )
                shell_compile = compile_kotlin(
                    shell_current,
                    filename="shell.kt",
                    compile_timeout=self.settings.kotlin_compile_timeout,
                )
                if shell_compile.stage == "ambiente":
                    diagnostic = shell_compile.detail
                    logger.warning("%s", shell_compile.detail)
                    break

                if not shell_compile.success:
                    diagnostic = (
                        "Falha ao compilar o esqueleto shell.kt antes da auditoria:\n"
                        + format_validation_report(shell_compile)
                    )
                    solution_current = ""
                else:
                    # 3. Aciona o Auditor para implementar o gabarito
                    self._emit(
                        "auditing",
                        f"Tentativa {attempt}/{max_attempts}: Auditor Técnico implementando solução de referência...",
                        attempt=attempt,
                        max_attempts=max_attempts,
                    )
                    solution_task = self.factory.create_solution_task(
                        agent=agents.auditor,
                        readme=readme_current,
                        shell=shell_current,
                    )
                    audit_crew = Crew(
                        agents=[agents.auditor],
                        tasks=[solution_task],
                        process=Process.sequential,
                    )
                    if not safe_kickoff(audit_crew, f"gabarito (tentativa {attempt})"):
                        diagnostic = (
                            diagnostic
                            or "Ciclo interrompido por erro de API antes de concluir a auditoria."
                        )
                        break

                    raw_audit = str(solution_task.output) if solution_task.output else ""
                    solution_current = extract_code(raw_audit, "GABARITO")

                    if not solution_current:
                        diagnostic = (
                            "O Auditor Técnico não produziu uma solução de referência no formato esperado."
                        )
                    else:
                        solution_current = preserve_shell_main(solution_current, shell_current)
                        self._emit(
                            "testing",
                            f"Tentativa {attempt}/{max_attempts}: compilando main.kt e executando casos de teste...",
                            attempt=attempt,
                            max_attempts=max_attempts,
                        )
                        audit_ok, audit_diag, env_blocked = self._evaluate_solution(
                            solution_current, readme_current
                        )
                        diagnostic = audit_diag

                        if env_blocked:
                            break

                        # Autorreparo rápido do Auditor (pois o shell.kt já compilou!)
                        if not audit_ok:
                            logger.info(
                                "shell.kt compilou, mas gabarito falhou; tentando autorreparo do Auditor."
                            )
                            self._emit(
                                "auditing",
                                f"Tentativa {attempt}/{max_attempts}: gabarito falhou; Auditor tentando autorreparo...",
                                attempt=attempt,
                                max_attempts=max_attempts,
                            )
                            repair_task = self.factory.create_solution_repair_task(
                                agent=agents.auditor,
                                readme=readme_current,
                                shell=shell_current,
                                previous_solution=solution_current,
                                diagnostic=diagnostic,
                            )
                            repair_crew = Crew(
                                agents=[agents.auditor],
                                tasks=[repair_task],
                                process=Process.sequential,
                            )
                            if safe_kickoff(repair_crew, f"autorreparo gabarito (tentativa {attempt})"):
                                raw_repair = str(repair_task.output) if repair_task.output else ""
                                repaired_solution = extract_code(raw_repair, "GABARITO")
                                if repaired_solution:
                                    repaired_solution = preserve_shell_main(
                                        repaired_solution, shell_current
                                    )
                                    rep_ok, rep_diag, rep_env = self._evaluate_solution(
                                        repaired_solution, readme_current
                                    )
                                    solution_current = repaired_solution
                                    diagnostic = rep_diag
                                    audit_ok = rep_ok
                                    if rep_env:
                                        break

                        if audit_ok:
                            logger.info("Compilação e todos os testes passaram — questão validada.")
                            approved = True
                            if attempt == 1:
                                pass_at_1 = True
                            break

            logger.warning("Falhas detectadas na tentativa %d:\n%s", attempt, diagnostic)
            self._emit(
                "attempt_failed",
                f"Falhas detectadas na tentativa {attempt}/{max_attempts}.",
                attempt=attempt,
                max_attempts=max_attempts,
                diagnostic=diagnostic,
            )
            if attempt == max_attempts:
                logger.warning("Limite de tentativas atingido sem consistência técnica total.")
                break

            logger.info("Enviando diagnóstico ao Especialista para correção...")
            self._emit(
                "fixing",
                f"Enviando diagnóstico da tentativa {attempt}/{max_attempts} ao Especialista POO para correção...",
                attempt=attempt,
                max_attempts=max_attempts,
            )
            fix_task = self.factory.create_fix_task(
                agent=agents.specialist,
                readme=readme_current,
                shell=shell_current,
                diagnostic=diagnostic,
                context=description,
                repo_examples=examples,
                topics_text=topics_text,
                current_solution=solution_current,
            )
            fix_crew = Crew(
                agents=[agents.specialist],
                tasks=[fix_task],
                process=Process.sequential,
            )
            if not safe_kickoff(fix_crew, f"correção (tentativa {attempt})"):
                break

            raw_fix = str(fix_task.output) if fix_task.output else ""
            new_readme = extract_block(raw_fix, "README", tolerant=True)
            new_shell = extract_code(raw_fix, "SHELL")

            if new_readme and new_shell and extract_readme_tests(new_readme):
                readme_current, shell_current = new_readme, new_shell
            else:
                logger.warning(
                    "Correção incompleta recebida do Especialista; mantendo versão anterior."
                )

        return (
            approved,
            pass_at_1,
            attempts_used,
            readme_current,
            shell_current,
            solution_current,
            diagnostic,
            last_skeleton,
            last_readme_lint,
        )

    def _evaluate_solution(self, solution_code: str, readme: str) -> tuple[bool, str, bool]:
        """Valida ausência de println no domínio e compila/executa `main.kt` contra os testes."""
        if has_domain_println(solution_code):
            return (
                False,
                "Violação de arquitetura na solução (main.kt): chamada 'print'/'println' "
                "encontrada nas classes de domínio (apenas a função main pode imprimir).",
                False,
            )

        tests = extract_readme_tests(readme)
        result = compile_and_run(
            solution_code,
            tests,
            compile_timeout=self.settings.kotlin_compile_timeout,
            exec_timeout=self.settings.kotlin_exec_timeout,
            jvm_max_heap=self.settings.jvm_max_heap,
            isolate_env=self.settings.isolate_execution_env,
        )
        report_text = format_validation_report(result)
        if result.stage == "ambiente":
            logger.warning("%s", result.detail)
            return False, report_text, True
        return result.success, report_text, False

    def generate(
        self,
        *,
        description: str,
        question_name: str,
        topics: list[str] | None = None,
        examples: str | None = None,
        output_dir: str | Path | None = None,
        activity_type: str | None = None,
        hybrid_detection: bool = False,
    ) -> RunReport:
        """Executa o fluxo completo: preparação de contexto -> geração inicial -> auditoria -> salvamento."""
        from crewai import Crew, Process

        t_start = time.time()
        tracker = CostTrackerCallback(fallback_prices_1m=self.settings.fallback_prices_1m)
        agents = self.factory.create_agents(verbose=self.verbose)
        catalog = load_topics_raw(self.settings.topics_file)

        with tracker.track():
            self._emit("preparing", "Analisando tópicos de POO e carregando exemplos de referência...")
            if topics is None or examples is None:
                llm_caller = lambda prompt: call_llm(agents.llm_auditor, prompt)  # noqa: E731
                selected_topics, prepared_examples = prepare_context(
                    description=description,
                    repo_path=self.settings.repo_path,
                    llm_caller=llm_caller,
                    topics=topics,
                    max_chars=self.settings.max_context_chars,
                    hybrid_detection=hybrid_detection,
                    patterns_file=self.settings.patterns_file,
                    catalog=catalog,
                )
            else:
                selected_topics = list(topics)
                prepared_examples = examples

            topics_text = ", ".join(
                catalog[t]["titulo"] for t in selected_topics if t in catalog
            ) or ", ".join(selected_topics)

            readme_current = ""
            shell_current = ""
            kickoff_ok = False

            # Geração inicial com retry caso os blocos venham incompletos
            for init_try in range(1, self.settings.max_initial_retries + 1):
                draft_task = self.factory.create_draft_task(
                    agent=agents.designer,
                    description=description,
                    topics_text=topics_text,
                    examples=prepared_examples,
                )
                readme_task = self.factory.create_readme_task(
                    agent=agents.specialist,
                    description=description,
                    topics_text=topics_text,
                    activity_type=activity_type,
                )
                shell_task = self.factory.create_shell_task(
                    agent=agents.specialist,
                    description=description,
                    topics_text=topics_text,
                )
                gen_crew = Crew(
                    agents=[agents.designer, agents.specialist],
                    tasks=[draft_task, readme_task, shell_task],
                    process=Process.sequential,
                )
                logger.info(
                    "Gerando questão (tentativa inicial %d/%d)...",
                    init_try,
                    self.settings.max_initial_retries,
                )
                self._emit(
                    "generating",
                    f"Designer e Especialista gerando rascunho, README.md e shell.kt (rodada {init_try}/{self.settings.max_initial_retries})...",
                )
                kickoff_ok = safe_kickoff(gen_crew, f"geração inicial ({init_try})")
                if not kickoff_ok:
                    continue

                raw_readme = str(readme_task.output) if readme_task.output else ""
                raw_shell = str(shell_task.output) if shell_task.output else ""
                readme_current = extract_block(raw_readme, "README", tolerant=True)
                shell_current = extract_code(raw_shell, "SHELL")

                if readme_current and shell_current and extract_readme_tests(readme_current):
                    break
                logger.warning(
                    "Geração inicial incompleta (tentativa %d/%d); tentando novamente.",
                    init_try,
                    self.settings.max_initial_retries,
                )

            approved = False
            pass_at_1 = False
            attempts_used = 0
            solution_current = ""
            diagnostic = ""
            skeleton_res: SkeletonCheckResult | None = None
            readme_res: ReadmeLintResult | None = None

            if not (kickoff_ok and readme_current and shell_current and extract_readme_tests(readme_current)):
                diagnostic = (
                    "Falha na geração inicial: blocos README/SHELL ausentes ou sem casos de teste válidos."
                )
            else:
                (
                    approved,
                    pass_at_1,
                    attempts_used,
                    readme_current,
                    shell_current,
                    solution_current,
                    diagnostic,
                    skeleton_res,
                    readme_res,
                ) = self._run_audit_and_fix_cycle(
                    agents=agents,
                    readme_current=readme_current,
                    shell_current=shell_current,
                    description=description,
                    topics_text=topics_text,
                    examples=prepared_examples,
                )

        tracker.sync_from_llms(
            [agents.llm_designer, agents.llm_specialist, agents.llm_auditor]
        )
        elapsed = round(time.time() - t_start, 2)
        report = RunReport(
            approved=approved,
            pass_at_1=pass_at_1,
            attempts_used=attempts_used,
            elapsed_seconds=elapsed,
            costs=tracker.summary(),
            topics=selected_topics,
            diagnostic="" if approved else diagnostic,
            skeleton_check=skeleton_res,
            readme_lint=readme_res,
            models_used={
                "designer": self.settings.models.designer.model,
                "specialist": self.settings.models.specialist.model,
                "auditor": self.settings.models.auditor.model,
            },
        )

        target_output = Path(output_dir) if output_dir is not None else self.settings.output_dir
        self._emit("saving", f"Salvando artefatos da questão '{question_name}'...")
        save_question(
            output_dir=target_output,
            name=question_name,
            readme=readme_current,
            solution=solution_current,
            skeleton=shell_current,
            prompt=description,
            diagnostic="" if approved else diagnostic,
            report=report,
        )
        return report

    def validate_directory(self, question_dir: str | Path) -> dict[str, object]:
        """Revalida offline uma questão já salva em disco (sem chamar LLM)."""
        artifacts = load_question(question_dir)
        readme_lint = lint_readme(artifacts.readme, min_tests=self.settings.min_test_cases)
        skeleton_check = (
            check_skeleton_compliance(artifacts.shell_kt)
            if artifacts.shell_kt
            else SkeletonCheckResult(valid=False, message="Arquivo src/kt/shell.kt ausente.", has_main=False)
        )

        shell_compile = (
            compile_kotlin(
                artifacts.shell_kt,
                filename="shell.kt",
                compile_timeout=self.settings.kotlin_compile_timeout,
            )
            if artifacts.shell_kt
            else ValidationResult(success=False, stage="compilacao_shell", detail="shell.kt ausente.")
        )

        main_has_print = has_domain_println(artifacts.main_kt) if artifacts.main_kt else False
        tests = extract_readme_tests(artifacts.readme)
        if artifacts.main_kt:
            main_run = compile_and_run(
                artifacts.main_kt,
                tests,
                compile_timeout=self.settings.kotlin_compile_timeout,
                exec_timeout=self.settings.kotlin_exec_timeout,
                jvm_max_heap=self.settings.jvm_max_heap,
                isolate_env=self.settings.isolate_execution_env,
            )
        else:
            main_run = ValidationResult(
                success=False,
                stage="compilacao",
                detail="Arquivo src/kt/main.kt ausente.",
            )

        all_ok = (
            readme_lint.valid
            and skeleton_check.valid
            and shell_compile.success
            and (not main_has_print)
            and main_run.success
        )

        return {
            "valid": all_ok,
            "name": artifacts.name,
            "readme_lint": readme_lint,
            "skeleton_check": skeleton_check,
            "shell_compile": shell_compile,
            "main_has_domain_println": main_has_print,
            "main_execution": main_run,
        }

    def fix_directory(
        self,
        question_dir: str | Path,
        *,
        topics: list[str] | None = None,
    ) -> RunReport:
        """Executa o ciclo de auditoria e autocorreção em uma questão existente no disco."""
        t_start = time.time()
        folder = Path(question_dir).expanduser().resolve()
        artifacts = load_question(folder)

        if not artifacts.readme or not artifacts.shell_kt:
            raise ValueError(
                f"A pasta '{folder}' precisa conter README.md e src/kt/shell.kt para executar fix."
            )

        tracker = CostTrackerCallback(fallback_prices_1m=self.settings.fallback_prices_1m)
        agents = self.factory.create_agents(verbose=self.verbose)
        catalog = load_topics_raw(self.settings.topics_file)
        description = artifacts.prompt or artifacts.name

        with tracker.track():
            self._emit("preparing", f"Carregando contexto e tópicos para reauditar '{artifacts.name}'...")
            llm_caller = lambda prompt: call_llm(agents.llm_auditor, prompt)  # noqa: E731
            selected_topics, prepared_examples = prepare_context(
                description=description,
                repo_path=self.settings.repo_path,
                llm_caller=llm_caller,
                topics=topics,
                max_chars=self.settings.max_context_chars,
                patterns_file=self.settings.patterns_file,
                catalog=catalog,
            )
            topics_text = ", ".join(
                catalog[t]["titulo"] for t in selected_topics if t in catalog
            ) or ", ".join(selected_topics)

            (
                approved,
                pass_at_1,
                attempts_used,
                new_readme,
                new_shell,
                new_solution,
                diagnostic,
                skeleton_res,
                readme_res,
            ) = self._run_audit_and_fix_cycle(
                agents=agents,
                readme_current=artifacts.readme,
                shell_current=artifacts.shell_kt,
                description=description,
                topics_text=topics_text,
                examples=prepared_examples,
            )

        tracker.sync_from_llms(
            [agents.llm_designer, agents.llm_specialist, agents.llm_auditor]
        )
        elapsed = round(time.time() - t_start, 2)
        report = RunReport(
            approved=approved,
            pass_at_1=pass_at_1,
            attempts_used=attempts_used,
            elapsed_seconds=elapsed,
            costs=tracker.summary(),
            topics=selected_topics,
            diagnostic="" if approved else diagnostic,
            skeleton_check=skeleton_res,
            readme_lint=readme_res,
            models_used={
                "designer": self.settings.models.designer.model,
                "specialist": self.settings.models.specialist.model,
                "auditor": self.settings.models.auditor.model,
            },
        )

        save_question(
            output_dir=folder.parent,
            name=folder.name,
            readme=new_readme,
            solution=new_solution,
            skeleton=new_shell,
            prompt=artifacts.prompt,
            diagnostic="" if approved else diagnostic,
            report=report,
            sanitize_name=False,
        )
        return report


def run_generation(
    description: str,
    question_name: str,
    topics: list[str] | None = None,
    examples: str | None = None,
    output_dir: str | Path | None = None,
    settings: ForjaSettings | None = None,
) -> RunReport:
    """Função de conveniência para executar a geração completa de uma questão."""
    pipeline = ForjaPipeline(settings=settings)
    return pipeline.generate(
        description=description,
        question_name=question_name,
        topics=topics,
        examples=examples,
        output_dir=output_dir,
    )
