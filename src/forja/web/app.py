"""Aplicação Starlette do Forja Studio e launcher Uvicorn."""

from __future__ import annotations

import threading
import time
import webbrowser
from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from forja.web.routes_config import config_routes
from forja.web.routes_questions import questions_routes
from forja.web.routes_topics import topics_routes

STATIC_DIR = Path(__file__).resolve().parent / "static"


async def index_page(request: Request) -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


def create_app() -> Starlette:
    routes = [
        Route("/", index_page, methods=["GET"]),
        *config_routes,
        *topics_routes,
        *questions_routes,
        Mount("/static", app=StaticFiles(directory=str(STATIC_DIR)), name="static"),
    ]
    return Starlette(debug=False, routes=routes)


def run_server(
    *,
    host: str = "127.0.0.1",
    port: int = 8000,
    open_browser: bool = True,
) -> None:
    import uvicorn

    url = f"http://{host}:{port}"
    print(f"Forja Studio disponível em: {url}")

    if open_browser:
        def _open() -> None:
            time.sleep(0.8)
            webbrowser.open(url)

        threading.Thread(target=_open, daemon=True).start()

    uvicorn.run(create_app(), host=host, port=port, log_level="warning")
