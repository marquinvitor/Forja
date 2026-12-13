"""Rotas de API para o catálogo de tópicos de POO e detecção automática."""

from __future__ import annotations

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from forja.config import load_settings
from forja.topics import detect_topics, load_topics_raw, resolve_prerequisites


async def list_topics(request: Request) -> JSONResponse:
    settings = load_settings()
    catalog = load_topics_raw(settings.topics_file)
    items = []
    for tid, entry in catalog.items():
        items.append(
            {
                "id": tid,
                "titulo": entry["titulo"],
                "requer": entry.get("requer", []),
                "prerequisitos_transitivos": resolve_prerequisites([tid], catalog),
                "palavras": entry.get("palavras", []),
                "exemplos": entry.get("exemplos", []),
            }
        )
    return JSONResponse({"topics": items})


async def detect_topics_endpoint(request: Request) -> JSONResponse:
    payload = await request.json()
    description = str(payload.get("description", "")).strip()
    settings = load_settings()
    catalog = load_topics_raw(settings.topics_file)

    if not description:
        return JSONResponse({"topics": [], "prerequisites": []})

    detected = detect_topics(description, llm_caller=None, catalog=catalog)
    prereqs = resolve_prerequisites(detected, catalog)
    return JSONResponse({"topics": detected, "prerequisites": prereqs})


topics_routes = [
    Route("/api/topics", list_topics, methods=["GET"]),
    Route("/api/topics/detect", detect_topics_endpoint, methods=["POST"]),
]
