"""Configurações do Forja carregadas via .env e/ou arquivo TOML opcional."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from pydantic import BaseModel, Field

DEFAULT_FALLBACK_PRICES_1M: dict[str, dict[str, float]] = {
    "gemini-3.5-flash-lite": {"input": 0.075, "output": 0.30},
    "gemini/gemini-3.5-flash-lite": {"input": 0.075, "output": 0.30},
    "gemini-3.8-flash": {"input": 0.15, "output": 0.60},
    "gemini/gemini-3.8-flash": {"input": 0.15, "output": 0.60},
}


def find_project_root() -> Path:
    """Resolve a raiz do projeto (pasta contendo pyproject.toml ou data/)."""
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / "pyproject.toml").exists() or (parent / "data").is_dir():
            return parent
    return Path.cwd()


class ModelConfig(BaseModel):
    """Configuração de um modelo LLM atribuído a um papel de agente."""

    model: str
    temperature: float = 0.5
    max_tokens: int = 16000
    max_retries: int = 3
    timeout: int = 600


class AgentsModelsConfig(BaseModel):
    """Configuração de modelos e temperaturas calibradas por agente."""

    designer: ModelConfig = Field(
        default_factory=lambda: ModelConfig(
            model="gemini/gemini-3.5-flash-lite",
            temperature=0.8,
            max_tokens=8000,
        )
    )
    specialist: ModelConfig = Field(
        default_factory=lambda: ModelConfig(
            model="gemini/gemini-3.8-flash",
            temperature=0.2,
            max_tokens=16000,
        )
    )
    auditor: ModelConfig = Field(
        default_factory=lambda: ModelConfig(
            model="gemini/gemini-3.5-flash-lite",
            temperature=0.2,
            max_tokens=16000,
        )
    )


class ForjaSettings(BaseModel):
    """Configurações consolidadas do sistema Forja (sem side effects no import)."""

    gemini_api_key: str = ""
    project_root: Path = Field(default_factory=find_project_root)
    repo_path: Path = Field(default_factory=lambda: Path("~/arcade/base").expanduser())
    output_dir: Path = Field(default_factory=lambda: find_project_root() / "output")
    data_dir: Path = Field(default_factory=lambda: find_project_root() / "data")

    activity_type: str = "TRAIN"
    max_attempts: int = 3
    max_initial_retries: int = 2
    min_test_cases: int = 5
    max_context_chars: int = 6000

    kotlin_compile_timeout: int = 240
    kotlin_exec_timeout: int = 15
    jvm_max_heap: str = "128m"
    isolate_execution_env: bool = True

    models: AgentsModelsConfig = Field(default_factory=AgentsModelsConfig)
    fallback_prices_1m: dict[str, dict[str, float]] = Field(
        default_factory=lambda: {
            k: dict(v) for k, v in DEFAULT_FALLBACK_PRICES_1M.items()
        }
    )

    @property
    def topics_file(self) -> Path:
        return self.data_dir / "topicos.json"

    @property
    def patterns_file(self) -> Path:
        return self.data_dir / "padroes.json"

    def require_api_key(self) -> str:
        """Valida e retorna a GEMINI_API_KEY apenas quando um LLM for instanciado."""
        if not self.gemini_api_key:
            raise ValueError(
                "GEMINI_API_KEY não encontrada. Defina-a no arquivo .env ou na variável de ambiente."
            )
        return self.gemini_api_key


def _load_toml_config(toml_path: Path | None) -> dict[str, Any]:
    if toml_path is None or not toml_path.exists():
        return {}
    with toml_path.open("rb") as fh:
        data = tomllib.load(fh)
    # Suporta tanto um config.toml dedicado quanto seção [tool.forja] no pyproject.toml
    if "tool" in data and isinstance(data["tool"], dict) and "forja" in data["tool"]:
        return dict(data["tool"]["forja"])
    if "forja" in data and isinstance(data["forja"], dict):
        return dict(data["forja"])
    return dict(data)


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return float(raw)


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return int(raw)


def load_settings(
    env_file: Path | str | None = None,
    toml_file: Path | str | None = None,
) -> ForjaSettings:
    """Carrega configurações combinando defaults, TOML opcional e variáveis de ambiente (.env)."""
    root = find_project_root()

    dotenv_path = Path(env_file) if env_file is not None else root / ".env"
    if dotenv_path.exists():
        load_dotenv(dotenv_path=dotenv_path, override=False)
    else:
        load_dotenv(override=False)

    if toml_file is not None:
        cfg_toml_path = Path(toml_file)
    else:
        candidate = root / "forja.toml"
        cfg_toml_path = candidate if candidate.exists() else (root / "config.toml" if (root / "config.toml").exists() else None)

    toml_data = _load_toml_config(cfg_toml_path)
    models_toml = toml_data.get("models", {}) if isinstance(toml_data.get("models"), dict) else {}
    prices_toml = toml_data.get("fallback_prices_1m", {}) if isinstance(toml_data.get("fallback_prices_1m"), dict) else {}

    def _build_model_cfg(role: str, default_model: str, default_temp: float, default_max_tokens: int) -> ModelConfig:
        role_data = models_toml.get(role, {}) if isinstance(models_toml.get(role), dict) else {}
        env_prefix = f"FORJA_{role.upper()}"
        return ModelConfig(
            model=os.getenv(f"{env_prefix}_MODEL", role_data.get("model", default_model)),
            temperature=_env_float(f"{env_prefix}_TEMPERATURE", float(role_data.get("temperature", default_temp))),
            max_tokens=_env_int(f"{env_prefix}_MAX_TOKENS", int(role_data.get("max_tokens", default_max_tokens))),
            max_retries=_env_int(f"{env_prefix}_MAX_RETRIES", int(role_data.get("max_retries", 3))),
            timeout=_env_int(f"{env_prefix}_TIMEOUT", int(role_data.get("timeout", 600))),
        )

    merged_prices = {k: dict(v) for k, v in DEFAULT_FALLBACK_PRICES_1M.items()}
    for model_name, price_entry in prices_toml.items():
        if isinstance(price_entry, dict):
            merged_prices[model_name] = {
                "input": float(price_entry.get("input", 0.0)),
                "output": float(price_entry.get("output", 0.0)),
            }

    repo_raw = os.getenv("CAMINHO_REPO", toml_data.get("repo_path", "~/arcade/base"))
    output_raw = os.getenv("OUTPUT_DIR", toml_data.get("output_dir", str(root / "output")))
    data_raw = os.getenv("FORJA_DATA_DIR", toml_data.get("data_dir", str(root / "data")))

    return ForjaSettings(
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        project_root=root,
        repo_path=Path(repo_raw).expanduser(),
        output_dir=Path(output_raw).expanduser(),
        data_dir=Path(data_raw).expanduser(),
        activity_type=os.getenv("FORJA_ACTIVITY_TYPE", toml_data.get("activity_type", "TRAIN")),
        max_attempts=_env_int("FORJA_MAX_ATTEMPTS", int(toml_data.get("max_attempts", 3))),
        max_initial_retries=_env_int("FORJA_MAX_INITIAL_RETRIES", int(toml_data.get("max_initial_retries", 2))),
        min_test_cases=_env_int("FORJA_MIN_TEST_CASES", int(toml_data.get("min_test_cases", 5))),
        max_context_chars=_env_int("FORJA_MAX_CONTEXT_CHARS", int(toml_data.get("max_context_chars", 6000))),
        kotlin_compile_timeout=_env_int("FORJA_KOTLIN_COMPILE_TIMEOUT", int(toml_data.get("kotlin_compile_timeout", 240))),
        kotlin_exec_timeout=_env_int("FORJA_KOTLIN_EXEC_TIMEOUT", int(toml_data.get("kotlin_exec_timeout", 15))),
        jvm_max_heap=os.getenv("FORJA_JVM_MAX_HEAP", str(toml_data.get("jvm_max_heap", "128m"))),
        isolate_execution_env=os.getenv("FORJA_ISOLATE_ENV", str(toml_data.get("isolate_execution_env", "true"))).lower()
        not in {"0", "false", "no"},
        models=AgentsModelsConfig(
            designer=_build_model_cfg("designer", "gemini/gemini-3.5-flash-lite", 0.8, 8000),
            specialist=_build_model_cfg("specialist", "gemini/gemini-3.8-flash", 0.2, 16000),
            auditor=_build_model_cfg("auditor", "gemini/gemini-3.5-flash-lite", 0.2, 16000),
        ),
        fallback_prices_1m=merged_prices,
    )
