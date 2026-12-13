"""Criação sob demanda de LLMs, Agentes e Tasks CrewAI (sem globais nem side effects no import)."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any

from forja.config import ForjaSettings, ModelConfig
from forja.llm.prompts import load_prompt, render_prompt
from forja.validation.parser import add_line_numbers

logger = logging.getLogger(__name__)


@dataclass
class AgentBundle:
    """Conjunto de LLMs e Agentes CrewAI instanciados para uma execução."""

    llm_designer: Any
    llm_specialist: Any
    llm_auditor: Any
    designer: Any
    specialist: Any
    auditor: Any


class LLMFactory:
    """Fábrica sob demanda para LLMs, Agentes e Tasks CrewAI usando `ForjaSettings`."""

    def __init__(self, settings: ForjaSettings) -> None:
        self.settings = settings

    def create_llm(self, model_cfg: ModelConfig) -> Any:
        """Instancia um `crewai.LLM` configurado via LiteLLM resolvendo a chave do provedor."""
        from crewai import LLM

        api_key = self.settings.resolve_api_key(model_cfg.model)
        os.environ.setdefault("CREWAI_DISABLE_PROMPT_CACHING", "true")

        kwargs: dict[str, Any] = {
            "model": model_cfg.model,
            "is_litellm": True,
            "temperature": model_cfg.temperature,
            "max_retries": model_cfg.max_retries,
            "timeout": model_cfg.timeout,
            "max_tokens": model_cfg.max_tokens,
        }
        if api_key:
            kwargs["api_key"] = api_key

        return LLM(**kwargs)

    def create_agents(self, *, verbose: bool = False) -> AgentBundle:
        """Cria sob demanda os 3 agentes CrewAI (Designer, Especialista, Auditor)."""
        from crewai import Agent

        llm_designer = self.create_llm(self.settings.models.designer)
        llm_specialist = self.create_llm(self.settings.models.specialist)
        llm_auditor = self.create_llm(self.settings.models.auditor)

        designer = Agent(
            role="Designer Instrucional de TI",
            goal="Criar enunciados claros aplicando os tópicos pedidos exatamente como o repositório os aplica.",
            backstory="Professor que transforma conceitos de programação em desafios práticos.",
            verbose=verbose,
            allow_delegation=False,
            max_iter=2,
            llm=llm_designer,
        )

        specialist = Agent(
            role="Especialista em POO Kotlin",
            goal="Garantir rigor técnico, sintaxe correta e gerar os arquivos finais em Kotlin.",
            backstory="Desenvolvedor sênior de Kotlin com foco em design patterns e ensino de POO.",
            verbose=verbose,
            allow_delegation=False,
            max_iter=2,
            llm=llm_specialist,
        )

        auditor = Agent(
            role="Auditor Técnico de Qualidade",
            goal=(
                "Produzir uma solução de referência completa e correta em Kotlin a partir do enunciado, "
                "para validar a consistência técnica da questão."
            ),
            backstory=(
                "Engenheiro de QA especialista em Kotlin, focado em garantir que toda questão publicada "
                "seja tecnicamente irretocável antes de chegar aos alunos. Não confia em enunciados: "
                "implementa a solução do zero e deixa a compilação/execução real falarem por si."
            ),
            verbose=verbose,
            allow_delegation=False,
            max_iter=2,
            llm=llm_auditor,
        )

        return AgentBundle(
            llm_designer=llm_designer,
            llm_specialist=llm_specialist,
            llm_auditor=llm_auditor,
            designer=designer,
            specialist=specialist,
            auditor=auditor,
        )

    def create_draft_task(
        self,
        *,
        agent: Any,
        description: str,
        topics_text: str,
        examples: str,
    ) -> Any:
        from crewai import Task

        prompt = render_prompt(
            "draft_task.txt",
            ENTRADA_USUARIO=description,
            TOPICOS_TXT=topics_text,
            ESCOPO=load_prompt("rules_scope.txt"),
            EXEMPLOS=examples,
            MIN_TESTES=self.settings.min_test_cases,
            REGRAS_MENSAGENS=load_prompt("rules_messages.txt"),
        )
        return Task(
            description=prompt,
            expected_output=(
                "Enunciado completo com título, descrição, domínio, objetivos, "
                "intro, regras, comandos e casos de teste."
            ),
            agent=agent,
        )

    def create_readme_task(
        self,
        *,
        agent: Any,
        description: str,
        topics_text: str,
        activity_type: str | None = None,
    ) -> Any:
        from crewai import Task

        prompt = render_prompt(
            "readme_task.txt",
            TIPO=activity_type or self.settings.activity_type,
            CONTEXTO_USUARIO=description,
            TOPICOS_TXT=topics_text,
            FORMATO_README=load_prompt("rules_readme_format.md"),
            REGRAS_TESTES=load_prompt("rules_tests.txt"),
        )
        return Task(
            description=prompt,
            expected_output="Um bloco <<<README>>> com o README.md completo, fechado com <<<END>>>.",
            agent=agent,
        )

    def create_shell_task(
        self,
        *,
        agent: Any,
        description: str,
        topics_text: str,
    ) -> Any:
        from crewai import Task

        prompt = render_prompt(
            "shell_task.txt",
            TOPICOS_TXT=topics_text,
            ESTILO_KOTLIN=load_prompt("rules_kotlin_style.txt"),
            REGRAS_MAIN=load_prompt("rules_main.txt"),
            CONTEXTO_USUARIO=description,
            SHELL_ESQUELETO_EXEMPLO=load_prompt("shell_example.kt"),
        )
        return Task(
            description=prompt,
            expected_output="Um bloco <<<SHELL>>> com o main.kt completo (esqueleto) fechado com <<<END>>>.",
            agent=agent,
        )

    def create_solution_task(
        self,
        *,
        agent: Any,
        readme: str,
        shell: str,
    ) -> Any:
        from crewai import Task

        prompt = render_prompt(
            "solution_task.txt",
            README=readme,
            SHELL=shell,
            ESTILO_KOTLIN=load_prompt("rules_kotlin_style.txt"),
        )
        return Task(
            description=prompt,
            expected_output="Um bloco <<<GABARITO>>> com o main.kt totalmente implementado, fechado com <<<END>>>.",
            agent=agent,
        )

    def create_solution_repair_task(
        self,
        *,
        agent: Any,
        readme: str,
        shell: str,
        previous_solution: str,
        diagnostic: str,
    ) -> Any:
        from crewai import Task

        prompt = render_prompt(
            "solution_repair_task.txt",
            DIAGNOSTICO=diagnostic,
            GABARITO_NUMERADO=add_line_numbers(previous_solution),
            README=readme,
            SHELL=shell,
            ESTILO_KOTLIN=load_prompt("rules_kotlin_style.txt"),
        )
        return Task(
            description=prompt,
            expected_output="Um bloco <<<GABARITO>>> com o main.kt corrigido, fechado com <<<END>>>.",
            agent=agent,
        )

    def create_fix_task(
        self,
        *,
        agent: Any,
        readme: str,
        shell: str,
        diagnostic: str,
        context: str,
        repo_examples: str,
        topics_text: str,
        current_solution: str = "",
    ) -> Any:
        from crewai import Task

        solution_section = ""
        if current_solution.strip():
            solution_section = (
                "\n--- GABARITO TESTADO PELO AUDITOR (COM NUMERAÇÃO DE LINHAS) ---\n"
                f"{add_line_numbers(current_solution)}\n"
            )

        prompt = render_prompt(
            "fix_task.txt",
            TOPICOS_TXT=topics_text,
            ESTILO_KOTLIN=load_prompt("rules_kotlin_style.txt"),
            EXEMPLOS_REPO=repo_examples,
            DIAGNOSTICO=diagnostic,
            SECAO_GABARITO=solution_section,
            README=readme,
            SHELL=shell,
            CONTEXTO=context,
            REGRAS_TESTES=load_prompt("rules_tests.txt"),
            REGRAS_MAIN=load_prompt("rules_main.txt"),
        )
        return Task(
            description=prompt,
            expected_output="Dois blocos <<<README>>> e <<<SHELL>>>, cada um fechado com <<<END>>>.",
            agent=agent,
        )


def call_llm(llm: Any, prompt: str) -> str:
    """Chamada direta ao LLM injetado (detecção de tópicos / resumo de exemplos)."""
    try:
        return str(llm.call([{"role": "user", "content": prompt}]))
    except Exception as err:  # noqa: BLE001
        logger.warning("call_llm falhou: %s: %s", type(err).__name__, err)
        return ""


def safe_kickoff(crew: Any, context: str) -> bool:
    """Executa `crew.kickoff()` capturando erros de API sem derrubar o pipeline."""
    try:
        crew.kickoff()
        return True
    except Exception as err:  # noqa: BLE001
        logger.error("Erro ao executar '%s': %s: %s", context, type(err).__name__, err)
        return False
