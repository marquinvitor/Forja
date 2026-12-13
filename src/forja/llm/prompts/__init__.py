"""Carregamento e renderização de templates de prompts externos."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parent


@lru_cache(maxsize=32)
def load_prompt(filename: str) -> str:
    """Lê um arquivo de template dentro de `src/forja/llm/prompts/`."""
    path = PROMPTS_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Template de prompt não encontrado: '{path}'")
    return path.read_text(encoding="utf-8").strip()


def render_prompt(filename: str, **variables: str | int) -> str:
    """Renderiza um template substituindo marcadores `{{CHAVE}}` sem conflitar com `{}` ou `$` do Kotlin."""
    rendered = load_prompt(filename)
    for key, value in variables.items():
        rendered = rendered.replace(f"{{{{{key}}}}}", str(value))
    return rendered


__all__ = ["PROMPTS_DIR", "load_prompt", "render_prompt"]
