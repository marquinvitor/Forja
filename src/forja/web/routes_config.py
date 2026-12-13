"""Rotas de API para configuração de chaves de API multiproviders, modelos por agente e paths."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from forja.config import (
    PROVIDER_CATALOG,
    PROVIDER_PRIMARY_ENV,
    ModelConfig,
    infer_provider,
    load_settings,
    mask_secret,
    save_env_variables,
    save_toml_settings,
)
from forja.validation.kotlin_runner import check_kotlin_toolchain


def _serialize_config() -> dict[str, Any]:
    settings = load_settings()
    ok_kt, kt_msg = check_kotlin_toolchain()

    providers: list[dict[str, Any]] = []
    for entry in PROVIDER_CATALOG:
        pid = entry["id"]
        raw_key = settings.get_provider_key(pid)
        providers.append(
            {
                **entry,
                "configured": (not entry["requires_key"]) or bool(raw_key),
                "masked_key": mask_secret(raw_key) if raw_key else "",
            }
        )

    models_payload = {}
    for role in ("designer", "specialist", "auditor"):
        cfg: ModelConfig = getattr(settings.models, role)
        provider = infer_provider(cfg.model)
        provider_ready = provider == "ollama" or bool(settings.get_provider_key(provider))
        models_payload[role] = {
            "model": cfg.model,
            "temperature": cfg.temperature,
            "max_tokens": cfg.max_tokens,
            "max_retries": cfg.max_retries,
            "timeout": cfg.timeout,
            "provider": provider,
            "provider_ready": provider_ready,
        }

    return {
        "providers": providers,
        "models": models_payload,
        "defaults": {
            "activity_type": settings.activity_type,
            "max_attempts": settings.max_attempts,
            "min_test_cases": settings.min_test_cases,
            "repo_path": str(settings.repo_path),
            "output_dir": str(settings.output_dir),
            "repo_available": settings.repo_path.exists() and settings.repo_path.is_dir(),
        },
        "toolchain": {
            "kotlin_ready": ok_kt,
            "message": kt_msg or "kotlinc e java disponíveis no PATH.",
        },
    }


async def get_config(request: Request) -> JSONResponse:
    return JSONResponse(_serialize_config())


async def update_keys(request: Request) -> JSONResponse:
    payload = await request.json()
    keys_input = payload.get("keys", {})
    if not isinstance(keys_input, dict):
        return JSONResponse({"error": "Campo 'keys' inválido."}, status_code=400)

    settings = load_settings()
    env_updates: dict[str, str | None] = {}

    for provider_id, value in keys_input.items():
        env_var = PROVIDER_PRIMARY_ENV.get(provider_id)
        if not env_var:
            continue
        if value is None:
            continue
        str_val = str(value).strip()
        # Ignora se o usuário não alterou (enviou marcador mascarado)
        if "••••" in str_val:
            continue
        env_updates[env_var] = str_val  # "" remove a chave

    if env_updates:
        save_env_variables(settings.env_file, env_updates)

    return JSONResponse(_serialize_config())


async def update_models(request: Request) -> JSONResponse:
    payload = await request.json()
    settings = load_settings()

    models_in = payload.get("models")
    if isinstance(models_in, dict):
        for role in ("designer", "specialist", "auditor"):
            role_in = models_in.get(role)
            if not isinstance(role_in, dict):
                continue
            current: ModelConfig = getattr(settings.models, role)
            new_model = str(role_in.get("model", current.model)).strip()
            if not new_model:
                return JSONResponse(
                    {"error": f"Modelo inválido para o agente '{role}'."}, status_code=400
                )
            temp = float(role_in.get("temperature", current.temperature))
            temp = max(0.0, min(2.0, temp))
            max_tok = int(role_in.get("max_tokens", current.max_tokens))
            max_tok = max(512, min(128000, max_tok))
            setattr(
                settings.models,
                role,
                ModelConfig(
                    model=new_model,
                    temperature=round(temp, 2),
                    max_tokens=max_tok,
                    max_retries=current.max_retries,
                    timeout=current.timeout,
                ),
            )

    defaults_in = payload.get("defaults")
    if isinstance(defaults_in, dict):
        if "max_attempts" in defaults_in:
            settings.max_attempts = max(1, min(10, int(defaults_in["max_attempts"])))
        if "min_test_cases" in defaults_in:
            settings.min_test_cases = max(1, min(20, int(defaults_in["min_test_cases"])))
        if "activity_type" in defaults_in:
            act = str(defaults_in["activity_type"]).strip().upper()
            if act in {"TRAIN", "INFO", "CHALLENGE"}:
                settings.activity_type = act
        if "repo_path" in defaults_in and str(defaults_in["repo_path"]).strip():
            settings.repo_path = Path(str(defaults_in["repo_path"]).strip()).expanduser()
        if "output_dir" in defaults_in and str(defaults_in["output_dir"]).strip():
            settings.output_dir = Path(str(defaults_in["output_dir"]).strip()).expanduser()

    save_toml_settings(settings.toml_file, settings)
    return JSONResponse(_serialize_config())


config_routes = [
    Route("/api/config", get_config, methods=["GET"]),
    Route("/api/config/keys", update_keys, methods=["PUT"]),
    Route("/api/config/models", update_models, methods=["PUT"]),
]
