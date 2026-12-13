"""Modelos Pydantic centrais do Forja (casos de teste, validação, custos e relatórios)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class TestCase(BaseModel):
    """Caso de teste extraído de um bloco ```bash (#TEST_CASE) do README."""

    name: str
    input_data: str
    expected_output: str

    def to_legacy_dict(self) -> dict[str, str]:
        return {
            "nome": self.name,
            "input": self.input_data,
            "output": self.expected_output,
        }

    @classmethod
    def from_legacy_dict(cls, data: dict[str, Any]) -> "TestCase":
        return cls(
            name=str(data.get("nome") or data.get("name") or "teste"),
            input_data=str(data.get("input") or data.get("input_data") or ""),
            expected_output=str(data.get("output") or data.get("expected_output") or ""),
        )


class TestExecutionResult(BaseModel):
    """Resultado individual da execução de um TestCase contra o binário Kotlin."""

    index: int
    name: str
    passed: bool
    detail: str = ""

    def to_legacy_dict(self) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "teste": self.index,
            "nome": self.name,
            "ok": self.passed,
        }
        if self.detail:
            entry["detalhe"] = self.detail
        return entry


class SkeletonCheckResult(BaseModel):
    """Resultado da validação estática do esqueleto (shell.kt)."""

    valid: bool
    message: str
    violations: list[str] = Field(default_factory=list)
    has_domain_println: bool = False
    has_main: bool = True


class ReadmeLintResult(BaseModel):
    """Resultado da validação estrutural do README.md."""

    valid: bool
    has_front_matter: bool = False
    missing_sections: list[str] = Field(default_factory=list)
    has_mermaid: bool = False
    test_count: int = 0
    min_tests: int = 5
    issues: list[str] = Field(default_factory=list)


class ValidationResult(BaseModel):
    """Resultado consolidado de compilação/execução ou validação de artefatos."""

    success: bool
    stage: str
    detail: str = ""
    test_results: list[TestExecutionResult] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)

    def to_legacy_dict(self) -> dict[str, Any]:
        return {
            "sucesso": self.success,
            "etapa": self.stage,
            "detalhe": self.detail,
            "resultados": [r.to_legacy_dict() for r in self.test_results],
        }


class ModelCostBreakdown(BaseModel):
    """Consumo agregado de tokens e custo USD para um único modelo."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0
    calls: int = 0

    def to_legacy_dict(self) -> dict[str, Any]:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "custo_usd": self.cost_usd,
            "chamadas": self.calls,
        }


class CostSummary(BaseModel):
    """Resumo de tokens e custo USD de uma execução isolada."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0
    calls: int = 0
    by_model: dict[str, ModelCostBreakdown] = Field(default_factory=dict)

    def to_legacy_dict(self) -> dict[str, Any]:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "custo_usd": self.cost_usd,
            "chamadas": self.calls,
            "por_modelo": {
                model: breakdown.to_legacy_dict()
                for model, breakdown in self.by_model.items()
            },
        }


class ArtifactPaths(BaseModel):
    """Caminhos padronizados dos arquivos salvos de uma questão."""

    folder: Path
    readme: Path
    shell_kt: Path
    main_kt: Path
    prompt_txt: Path | None = None
    metadata_json: Path | None = None
    diagnostic_txt: Path | None = None

    def to_legacy_dict(self) -> dict[str, str]:
        return {
            "pasta": str(self.folder),
            "readme": str(self.readme),
            "shell_kt": str(self.shell_kt),
            "main_kt": str(self.main_kt),
        }


class QuestionArtifacts(BaseModel):
    """Conteúdo em memória dos arquivos de uma questão."""

    name: str
    readme: str = ""
    shell_kt: str = ""
    main_kt: str = ""
    prompt: str = ""


class RunReport(BaseModel):
    """Relatório completo de uma execução de geração/auditoria do Forja."""

    approved: bool
    pass_at_1: bool
    attempts_used: int
    elapsed_seconds: float
    costs: CostSummary = Field(default_factory=CostSummary)
    paths: ArtifactPaths | None = None
    topics: list[str] = Field(default_factory=list)
    diagnostic: str = ""
    skeleton_check: SkeletonCheckResult | None = None
    readme_lint: ReadmeLintResult | None = None
    models_used: dict[str, str] = Field(default_factory=dict)

    def to_legacy_dict(self) -> dict[str, Any]:
        return {
            "aprovado": self.approved,
            "pass_at_1": self.pass_at_1,
            "tentativas_usadas": self.attempts_used,
            "tempo_segundos": self.elapsed_seconds,
            "custos": self.costs.to_legacy_dict(),
            "caminhos": self.paths.to_legacy_dict() if self.paths else {},
            "topicos": list(self.topics),
            "diagnostico": self.diagnostic,
        }
