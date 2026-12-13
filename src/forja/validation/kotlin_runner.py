"""Compilação (shell.kt e main.kt) com kotlinc e execução isolada com java."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Sequence

from forja.models import TestCase, TestExecutionResult, ValidationResult
from forja.validation.parser import compare_output


def check_kotlin_toolchain() -> tuple[bool, str]:
    """Verifica se `kotlinc` e `java` estão disponíveis no PATH."""
    if shutil.which("kotlinc") is None or shutil.which("java") is None:
        return (
            False,
            "kotlinc/java não encontrados no PATH. Instale com SDKMAN: 'sdk install kotlin' (e um JDK).",
        )
    return True, ""


def _build_isolated_env() -> dict[str, str]:
    """Constrói ambiente mínimo para execução isolada da JVM (sem vazar segredos como GEMINI_API_KEY)."""
    allowed_keys = ("PATH", "JAVA_HOME", "LANG", "LC_ALL", "TMPDIR")
    env = {key: os.environ[key] for key in allowed_keys if key in os.environ}
    env.setdefault("LC_ALL", "C.UTF-8")
    return env


def compile_kotlin(
    code: str,
    *,
    filename: str = "shell.kt",
    compile_timeout: int = 240,
) -> ValidationResult:
    """Compila um arquivo Kotlin (ex.: `shell.kt` como checagem fail-fast antes do Auditor)."""
    ok_env, env_msg = check_kotlin_toolchain()
    if not ok_env:
        return ValidationResult(success=False, stage="ambiente", detail=env_msg)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        (tmp_path / filename).write_text(code, encoding="utf-8")
        jar_name = Path(filename).with_suffix(".jar").name

        try:
            proc = subprocess.run(
                ["kotlinc", filename, "-include-runtime", "-d", jar_name],
                cwd=tmp_path,
                capture_output=True,
                text=True,
                timeout=compile_timeout,
            )
        except subprocess.TimeoutExpired:
            return ValidationResult(
                success=False,
                stage="compilacao_shell" if filename == "shell.kt" else "compilacao",
                detail=f"Timeout ao compilar {filename} (> {compile_timeout}s).",
            )

        if proc.returncode != 0:
            error_text = (proc.stderr or proc.stdout).strip()[:2000]
            return ValidationResult(
                success=False,
                stage="compilacao_shell" if filename == "shell.kt" else "compilacao",
                detail=error_text or f"kotlinc encerrou com código {proc.returncode} sem mensagem.",
            )

    return ValidationResult(success=True, stage="compilacao", detail="")


def _normalize_tests(tests: Sequence[TestCase | dict]) -> list[TestCase]:
    normalized: list[TestCase] = []
    for item in tests:
        if isinstance(item, TestCase):
            normalized.append(item)
        else:
            normalized.append(TestCase.from_legacy_dict(item))
    return normalized


def compile_and_run(
    kotlin_code: str,
    tests: Sequence[TestCase | dict],
    *,
    compile_timeout: int = 240,
    exec_timeout: int = 15,
    jvm_max_heap: str = "128m",
    isolate_env: bool = True,
) -> ValidationResult:
    """Compila a solução Kotlin com `kotlinc` e executa todos os casos de teste via `java`."""
    ok_env, env_msg = check_kotlin_toolchain()
    if not ok_env:
        return ValidationResult(success=False, stage="ambiente", detail=env_msg)

    parsed_tests = _normalize_tests(tests)
    if not parsed_tests:
        return ValidationResult(
            success=False,
            stage="testes",
            detail=(
                "Nenhum caso de teste válido no README "
                "(use blocos ```bash com '#TEST_CASE nome' e linhas '$comando')."
            ),
        )

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        (tmp_path / "main.kt").write_text(kotlin_code, encoding="utf-8")

        try:
            comp = subprocess.run(
                ["kotlinc", "main.kt", "-include-runtime", "-d", "main.jar"],
                cwd=tmp_path,
                capture_output=True,
                text=True,
                timeout=compile_timeout,
            )
        except subprocess.TimeoutExpired:
            return ValidationResult(
                success=False,
                stage="compilacao",
                detail=f"Timeout ao compilar (> {compile_timeout}s).",
            )

        if comp.returncode != 0:
            return ValidationResult(
                success=False,
                stage="compilacao",
                detail=(comp.stderr or comp.stdout).strip()[:2000]
                or f"kotlinc encerrou com código {comp.returncode}.",
            )

        run_env = _build_isolated_env() if isolate_env else None
        results: list[TestExecutionResult] = []
        all_passed = True

        for idx, test in enumerate(parsed_tests, start=1):
            try:
                proc = subprocess.run(
                    ["java", f"-Xmx{jvm_max_heap}", "-jar", "main.jar"],
                    cwd=tmp_path,
                    input=test.input_data,
                    capture_output=True,
                    text=True,
                    timeout=exec_timeout,
                    env=run_env,
                )
            except subprocess.TimeoutExpired:
                all_passed = False
                results.append(
                    TestExecutionResult(
                        index=idx,
                        name=test.name,
                        passed=False,
                        detail=(
                            f"Timeout (> {exec_timeout}s) — possível loop infinito "
                            "ou leitura além do esperado."
                        ),
                    )
                )
                continue

            if proc.returncode != 0:
                all_passed = False
                stderr_excerpt = proc.stderr.strip()[:800]
                stdout_excerpt = proc.stdout.strip()[:400]
                details = [f"Encerramento anormal em tempo de execução (código de saída {proc.returncode})."]
                if stderr_excerpt:
                    details.append(f"stderr:\n{stderr_excerpt}")
                if stdout_excerpt:
                    details.append(f"stdout:\n{stdout_excerpt}")
                results.append(
                    TestExecutionResult(
                        index=idx,
                        name=test.name,
                        passed=False,
                        detail="\n".join(details),
                    )
                )
            elif compare_output(test.expected_output, proc.stdout):
                results.append(TestExecutionResult(index=idx, name=test.name, passed=True))
            else:
                all_passed = False
                results.append(
                    TestExecutionResult(
                        index=idx,
                        name=test.name,
                        passed=False,
                        detail=(
                            "Saída divergente.\n"
                            f"--- Esperado ---\n{test.expected_output.strip()}\n"
                            f"--- Obtido ---\n{proc.stdout.strip()}"
                        ),
                    )
                )

        return ValidationResult(
            success=all_passed,
            stage="execucao" if all_passed else "testes",
            detail="" if all_passed else "Um ou mais casos de teste falharam.",
            test_results=results,
        )


def format_validation_report(result: ValidationResult | dict) -> str:
    """Formata um ValidationResult (ou dict legado) em texto legível para diagnóstico."""
    if isinstance(result, dict):
        if result.get("sucesso"):
            return "Todos os testes passaram. Compilação e execução consistentes."
        lines = [f"Etapa com falha: {result.get('etapa', 'desconhecida')}"]
        if result.get("detalhe"):
            lines.append(str(result["detalhe"]))
        for item in result.get("resultados", []):
            if not item.get("ok"):
                lines.append(
                    f"\n--- Teste {item.get('teste')} ({item.get('nome', '')}) ---\n"
                    f"{item.get('detalhe', '')}"
                )
        return "\n".join(lines)

    if result.success:
        return "Todos os testes passaram. Compilação e execução consistentes."

    lines = [f"Etapa com falha: {result.stage}"]
    if result.detail:
        lines.append(result.detail)
    for item in result.test_results:
        if not item.passed:
            lines.append(f"\n--- Teste {item.index} ({item.name}) ---\n{item.detail}")
    return "\n".join(lines)


# Aliases de compatibilidade
def compilar_e_executar(
    codigo_kt: str,
    testes: Sequence[TestCase | dict],
    timeout_execucao: int = 15,
) -> dict:
    return compile_and_run(
        codigo_kt,
        testes,
        exec_timeout=timeout_execucao,
    ).to_legacy_dict()


formatar_relatorio = format_validation_report
