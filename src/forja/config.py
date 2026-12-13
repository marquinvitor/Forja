"""Configurações do Forja carregadas via .env e/ou arquivo TOML opcional, com suporte multiproviders."""

from __future__ import annotations

import os
import re
import tomllib
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from pydantic import BaseModel, Field

PROVIDER_ENV_VARS: dict[str, tuple[str, ...]] = {
    "google": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "openai": ("OPENAI_API_KEY",),
    "anthropic": ("ANTHROPIC_API_KEY",),
    "groq": ("GROQ_API_KEY",),
    "openrouter": ("OPENROUTER_API_KEY",),
    "deepseek": ("DEEPSEEK_API_KEY",),
    "mistral": ("MISTRAL_API_KEY",),
}

PROVIDER_PRIMARY_ENV: dict[str, str] = {
    provider: env_vars[0] for provider, env_vars in PROVIDER_ENV_VARS.items()
}

PROVIDER_CATALOG: list[dict[str, Any]] = [
    {
        "id": "google",
        "name": "Google Gemini",
        "env_var": "GEMINI_API_KEY",
        "requires_key": True,
        "docs_url": "https://aistudio.google.com/apikey",
        "models": [
            {"id": "gemini/gemini-3.5-flash-lite", "label": "Gemini 3.5 Flash-Lite (rápido / econômico)"},
            {"id": "gemini/gemini-3.8-flash", "label": "Gemini 3.8 Flash (equilibrado)"},
            {"id": "gemini/gemini-2.5-flash-lite", "label": "Gemini 2.5 Flash-Lite"},
            {"id": "gemini/gemini-2.5-flash", "label": "Gemini 2.5 Flash"},
            {"id": "gemini/gemini-2.5-pro", "label": "Gemini 2.5 Pro"},
        ],
    },
    {
        "id": "openai",
        "name": "OpenAI",
        "env_var": "OPENAI_API_KEY",
        "requires_key": True,
        "docs_url": "https://platform.openai.com/api-keys",
        "models": [
            {"id": "openai/gpt-4.1-mini", "label": "GPT-4.1 Mini (rápido / econômico)"},
            {"id": "openai/gpt-4.1", "label": "GPT-4.1 (alta precisão)"},
            {"id": "openai/gpt-4o-mini", "label": "GPT-4o Mini"},
            {"id": "openai/gpt-4o", "label": "GPT-4o"},
            {"id": "openai/o4-mini", "label": "o4-mini (raciocínio)"},
        ],
    },
    {
        "id": "anthropic",
        "name": "Anthropic Claude",
        "env_var": "ANTHROPIC_API_KEY",
        "requires_key": True,
        "docs_url": "https://console.anthropic.com/settings/keys",
        "models": [
            {"id": "anthropic/claude-haiku-4-5", "label": "Claude Haiku 4.5 (rápido)"},
            {"id": "anthropic/claude-sonnet-4-5", "label": "Claude Sonnet 4.5 (equilibrado)"},
            {"id": "anthropic/claude-3-5-haiku-latest", "label": "Claude 3.5 Haiku"},
            {"id": "anthropic/claude-3-7-sonnet-latest", "label": "Claude 3.7 Sonnet"},
        ],
    },
    {
        "id": "groq",
        "name": "Groq",
        "env_var": "GROQ_API_KEY",
        "requires_key": True,
        "docs_url": "https://console.groq.com/keys",
        "models": [
            {"id": "groq/llama-3.3-70b-versatile", "label": "Llama 3.3 70B Versatile"},
            {"id": "groq/qwen-qwq-32b", "label": "Qwen QwQ 32B"},
        ],
    },
    {
        "id": "openrouter",
        "name": "OpenRouter",
        "env_var": "OPENROUTER_API_KEY",
        "requires_key": True,
        "docs_url": "https://openrouter.ai/keys",
        "models": [
            {"id": "openrouter/google/gemini-2.5-flash", "label": "Gemini 2.5 Flash (OpenRouter)"},
            {"id": "openrouter/anthropic/claude-sonnet-4", "label": "Claude Sonnet 4 (OpenRouter)"},
            {"id": "openrouter/openai/gpt-4.1-mini", "label": "GPT-4.1 Mini (OpenRouter)"},
        ],
    },
    {
        "id": "deepseek",
        "name": "DeepSeek",
        "env_var": "DEEPSEEK_API_KEY",
        "requires_key": True,
        "docs_url": "https://platform.deepseek.com/api_keys",
        "models": [
            {"id": "deepseek/deepseek-chat", "label": "DeepSeek Chat"},
            {"id": "deepseek/deepseek-reasoner", "label": "DeepSeek Reasoner"},
        ],
    },
    {
        "id": "ollama",
        "name": "Ollama (Local)",
        "env_var": "",
        "requires_key": False,
        "docs_url": "https://ollama.com",
        "models": [
            {"id": "ollama/qwen2.5-coder:14b", "label": "Qwen 2.5 Coder 14B (local)"},
            {"id": "ollama/llama3.1:8b", "label": "Llama 3.1 8B (local)"},
        ],
    },
]

DEFAULT_FALLBACK_PRICES_1M: dict[str, dict[str, float]] = {
    "gemini-3.5-flash-lite": {"input": 0.075, "output": 0.30},
    "gemini/gemini-3.5-flash-lite": {"input": 0.075, "output": 0.30},
    "gemini-3.8-flash": {"input": 0.15, "output": 0.60},
    "gemini/gemini-3.8-flash": {"input": 0.15, "output": 0.60},
    "gemini-2.5-flash-lite": {"input": 0.10, "output": 0.40},
    "gemini-2.5-flash": {"input": 0.15, "output": 0.60},
    "gemini-2.5-pro": {"input": 1.25, "output": 10.00},
    "gpt-4.1-mini": {"input": 0.40, "output": 1.60},
    "gpt-4.1": {"input": 2.00, "output": 8.00},
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "gpt-4o": {"input": 2.50, "output": 10.00},
    "claude-haiku-4-5": {"input": 0.80, "output": 4.00},
    "claude-sonnet-4-5": {"input": 3.00, "output": 15.00},
    "deepseek-chat": {"input": 0.27, "output": 1.10},
}


def find_project_root() -> Path:
    """Resolve a raiz do projeto (pasta contendo pyproject.toml ou data/)."""
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / "pyproject.toml").exists() or (parent / "data").is_dir():
            return parent
    return Path.cwd()


def infer_provider(model_name: str) -> str:
    """Infere o provedor de API a partir do identificador LiteLLM do modelo."""
    normalized = model_name.strip().lower()
    if "/" in normalized:
        prefix = normalized.split("/", 1)[0]
        if prefix in {"gemini", "google", "vertex_ai"}:
            return "google"
        if prefix in {"openai", "azure"}:
            return "openai"
        if prefix in {"anthropic"}:
            return "anthropic"
        if prefix in {"groq", "openrouter", "deepseek", "mistral", "ollama"}:
            return prefix
    if normalized.startswith("gemini"):
        return "google"
    if normalized.startswith(("gpt-", "o1", "o3", "o4", "chatgpt")):
        return "openai"
    if normalized.startswith("claude"):
        return "anthropic"
    if normalized.startswith("deepseek"):
        return "deepseek"
    if normalized.startswith("mistral"):
        return "mistral"
    return "google"


def mask_secret(value: str) -> str:
    """Mascara uma chave de API preservando apenas prefixo/sufixo para conferência visual."""
    clean = value.strip()
    if not clean:
        return ""
    if len(clean) <= 8:
        return "•" * len(clean)
    return f"{clean[:4]}••••{clean[-4:]}"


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
    api_keys: dict[str, str] = Field(default_factory=dict)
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

    @property
    def env_file(self) -> Path:
        return self.project_root / ".env"

    @property
    def toml_file(self) -> Path:
        return self.project_root / "forja.toml"

    def get_provider_key(self, provider: str) -> str:
        """Retorna a chave de API configurada para um provedor específico."""
        if provider in self.api_keys and self.api_keys[provider]:
            return self.api_keys[provider]
        if provider == "google" and self.gemini_api_key:
            return self.gemini_api_key
        for env_var in PROVIDER_ENV_VARS.get(provider, ()):
            val = os.getenv(env_var, "")
            if val:
                return val
        return ""

    def resolve_api_key(self, model_name: str) -> str | None:
        """Resolve e valida a chave de API adequada ao provedor do modelo informado.

        Modelos locais (ex.: `ollama/...`) retornam `None` sem exigir chave.
        """
        provider = infer_provider(model_name)
        if provider == "ollama":
            return None

        key = self.get_provider_key(provider)
        if not key:
            env_hint = PROVIDER_PRIMARY_ENV.get(provider, "API_KEY")
            raise ValueError(
                f"Chave de API para '{provider}' ({env_hint}) não encontrada "
                f"para o modelo '{model_name}'. Configure-a em Modelos & Chaves ou no .env."
            )
        return key

    def require_api_key(self, model_name: str | None = None) -> str:
        """Valida e retorna a chave de API (compatível com o legado GEMINI_API_KEY)."""
        if model_name:
            resolved = self.resolve_api_key(model_name)
            return resolved or ""
        key = self.get_provider_key("google")
        if not key:
            raise ValueError(
                "GEMINI_API_KEY não encontrada. Defina-a no arquivo .env ou em Modelos & Chaves."
            )
        return key


def _load_toml_config(toml_path: Path | None) -> dict[str, Any]:
    if toml_path is None or not toml_path.exists():
        return {}
    with toml_path.open("rb") as fh:
        data = tomllib.load(fh)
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


def _read_dotenv_values(dotenv_path: Path) -> dict[str, str]:
    """Lê valores atuais do arquivo .env diretamente para refletir alterações feitas via GUI."""
    if not dotenv_path.exists():
        return {}
    values: dict[str, str] = {}
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in {"'", '"'}:
            val = val[1:-1]
        values[key] = val
    return values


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

    dotenv_vals = _read_dotenv_values(dotenv_path)

    def _get_env(var: str, default: str = "") -> str:
        # Prioriza o .env atualizado em disco se a variável foi alterada pela GUI
        if var in dotenv_vals and dotenv_vals[var] != "":
            return dotenv_vals[var]
        return os.getenv(var, default)

    if toml_file is not None:
        cfg_toml_path = Path(toml_file)
    else:
        candidate = root / "forja.toml"
        cfg_toml_path = (
            candidate
            if candidate.exists()
            else (root / "config.toml" if (root / "config.toml").exists() else None)
        )

    toml_data = _load_toml_config(cfg_toml_path)
    models_toml = toml_data.get("models", {}) if isinstance(toml_data.get("models"), dict) else {}
    prices_toml = (
        toml_data.get("fallback_prices_1m", {})
        if isinstance(toml_data.get("fallback_prices_1m"), dict)
        else {}
    )

    def _build_model_cfg(
        role: str, default_model: str, default_temp: float, default_max_tokens: int
    ) -> ModelConfig:
        role_data = models_toml.get(role, {}) if isinstance(models_toml.get(role), dict) else {}
        env_prefix = f"FORJA_{role.upper()}"
        return ModelConfig(
            model=os.getenv(f"{env_prefix}_MODEL", role_data.get("model", default_model)),
            temperature=_env_float(
                f"{env_prefix}_TEMPERATURE", float(role_data.get("temperature", default_temp))
            ),
            max_tokens=_env_int(
                f"{env_prefix}_MAX_TOKENS", int(role_data.get("max_tokens", default_max_tokens))
            ),
            max_retries=_env_int(
                f"{env_prefix}_MAX_RETRIES", int(role_data.get("max_retries", 3))
            ),
            timeout=_env_int(f"{env_prefix}_TIMEOUT", int(role_data.get("timeout", 600))),
        )

    merged_prices = {k: dict(v) for k, v in DEFAULT_FALLBACK_PRICES_1M.items()}
    for model_name, price_entry in prices_toml.items():
        if isinstance(price_entry, dict):
            merged_prices[model_name] = {
                "input": float(price_entry.get("input", 0.0)),
                "output": float(price_entry.get("output", 0.0)),
            }

    api_keys: dict[str, str] = {}
    for provider, env_vars in PROVIDER_ENV_VARS.items():
        for var in env_vars:
            val = _get_env(var)
            if val:
                api_keys[provider] = val
                break

    repo_raw = toml_data.get("repo_path") or _get_env("CAMINHO_REPO", "~/arcade/base")
    output_raw = toml_data.get("output_dir") or _get_env("OUTPUT_DIR", str(root / "output"))
    data_raw = toml_data.get("data_dir") or _get_env("FORJA_DATA_DIR", str(root / "data"))

    return ForjaSettings(
        gemini_api_key=api_keys.get("google", ""),
        api_keys=api_keys,
        project_root=root,
        repo_path=Path(repo_raw).expanduser(),
        output_dir=Path(output_raw).expanduser(),
        data_dir=Path(data_raw).expanduser(),
        activity_type=os.getenv("FORJA_ACTIVITY_TYPE", toml_data.get("activity_type", "TRAIN")),
        max_attempts=_env_int("FORJA_MAX_ATTEMPTS", int(toml_data.get("max_attempts", 3))),
        max_initial_retries=_env_int(
            "FORJA_MAX_INITIAL_RETRIES", int(toml_data.get("max_initial_retries", 2))
        ),
        min_test_cases=_env_int("FORJA_MIN_TEST_CASES", int(toml_data.get("min_test_cases", 5))),
        max_context_chars=_env_int(
            "FORJA_MAX_CONTEXT_CHARS", int(toml_data.get("max_context_chars", 6000))
        ),
        kotlin_compile_timeout=_env_int(
            "FORJA_KOTLIN_COMPILE_TIMEOUT", int(toml_data.get("kotlin_compile_timeout", 240))
        ),
        kotlin_exec_timeout=_env_int(
            "FORJA_KOTLIN_EXEC_TIMEOUT", int(toml_data.get("kotlin_exec_timeout", 15))
        ),
        jvm_max_heap=os.getenv("FORJA_JVM_MAX_HEAP", str(toml_data.get("jvm_max_heap", "128m"))),
        isolate_execution_env=os.getenv(
            "FORJA_ISOLATE_ENV", str(toml_data.get("isolate_execution_env", "true"))
        ).lower()
        not in {"0", "false", "no"},
        models=AgentsModelsConfig(
            designer=_build_model_cfg("designer", "gemini/gemini-3.5-flash-lite", 0.8, 8000),
            specialist=_build_model_cfg("specialist", "gemini/gemini-3.8-flash", 0.2, 16000),
            auditor=_build_model_cfg("auditor", "gemini/gemini-3.5-flash-lite", 0.2, 16000),
        ),
        fallback_prices_1m=merged_prices,
    )


def save_env_variables(env_path: Path, updates: dict[str, str | None]) -> None:
    """Atualiza variáveis no arquivo `.env` preservando comentários e entradas não alteradas.

    - Se valor for string não vazia: cria ou atualiza `CHAVE=valor` e sincroniza `os.environ`.
    - Se valor for `""` ou `None`: remove a entrada do `.env` e de `os.environ`.
    """
    existing_lines = (
        env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    )
    remaining = dict(updates)
    new_lines: list[str] = []

    for line in existing_lines:
        match = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=", line)
        if match and match.group(1) in remaining:
            key = match.group(1)
            val = remaining.pop(key)
            if val:
                safe_val = val.replace("\n", "").strip()
                new_lines.append(f"{key}={safe_val}")
                os.environ[key] = safe_val
            else:
                os.environ.pop(key, None)
        else:
            new_lines.append(line)

    for key, val in remaining.items():
        if val:
            safe_val = val.replace("\n", "").strip()
            new_lines.append(f"{key}={safe_val}")
            os.environ[key] = safe_val
        else:
            os.environ.pop(key, None)

    env_path.parent.mkdir(parents=True, exist_ok=True)
    content = "\n".join(new_lines).rstrip() + "\n" if new_lines else ""
    env_path.write_text(content, encoding="utf-8")


def _toml_str(val: str) -> str:
    escaped = val.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def save_toml_settings(toml_path: Path, settings: ForjaSettings) -> None:
    """Persiste as configurações de modelos, tentativas e caminhos em `forja.toml`."""
    lines = [
        "# Configurações do Forja (gerado pela interface ou editado manualmente)",
        f"repo_path = {_toml_str(str(settings.repo_path))}",
        f"output_dir = {_toml_str(str(settings.output_dir))}",
        f"activity_type = {_toml_str(settings.activity_type)}",
        f"max_attempts = {int(settings.max_attempts)}",
        f"min_test_cases = {int(settings.min_test_cases)}",
        "",
    ]

    for role in ("designer", "specialist", "auditor"):
        cfg: ModelConfig = getattr(settings.models, role)
        lines.extend(
            [
                f"[models.{role}]",
                f"model = {_toml_str(cfg.model)}",
                f"temperature = {cfg.temperature:.2f}",
                f"max_tokens = {int(cfg.max_tokens)}",
                f"max_retries = {int(cfg.max_retries)}",
                f"timeout = {int(cfg.timeout)}",
                "",
            ]
        )

    toml_path.parent.mkdir(parents=True, exist_ok=True)
    toml_path.write_text("\n".join(lines), encoding="utf-8")
