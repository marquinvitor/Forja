"""Catálogo de tópicos de POO (carregado de data/topicos.json), detecção e pré-requisitos transitivos."""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from collections import deque
from pathlib import Path
from typing import Callable

from pydantic import BaseModel, Field

from forja.config import find_project_root

logger = logging.getLogger(__name__)


class TopicInfo(BaseModel):
    """Definição de um tópico de POO no catálogo."""

    id: str
    titulo: str
    requer: list[str] = Field(default_factory=list)
    palavras: list[str] = Field(default_factory=list)
    exemplos: list[str] = Field(default_factory=list)


def normalize_text(text: str) -> str:
    """Remove acentos e normaliza para minúsculas."""
    normalized = unicodedata.normalize("NFD", text.lower())
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


def default_topics_path() -> Path:
    return find_project_root() / "data" / "topicos.json"


def load_topics_raw(topics_file: Path | str | None = None) -> dict[str, dict]:
    """Carrega o catálogo bruto de tópicos a partir de data/topicos.json."""
    path = Path(topics_file) if topics_file is not None else default_topics_path()
    if not path.exists():
        raise FileNotFoundError(
            f"Catálogo de tópicos não encontrado em '{path}'. "
            "Verifique se data/topicos.json existe."
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Formato inválido em '{path}': esperado objeto JSON.")
    return data


def load_topics(topics_file: Path | str | None = None) -> dict[str, TopicInfo]:
    """Carrega o catálogo de tópicos como modelos TopicInfo tipados."""
    raw = load_topics_raw(topics_file)
    return {
        tid: TopicInfo(id=tid, **entry)
        for tid, entry in raw.items()
    }


def resolve_prerequisites(
    topic_ids: list[str],
    catalog: dict[str, dict] | dict[str, TopicInfo] | None = None,
) -> list[str]:
    """Resolve todos os pré-requisitos transitivos via BFS, evitando ciclos e duplicatas.

    Retorna apenas os pré-requisitos que não estão diretamente em `topic_ids`,
    preservando ordem determinística de descoberta.
    """
    cat = catalog if catalog is not None else load_topics_raw()
    requested = set(topic_ids)
    visited: set[str] = set(topic_ids)
    queue: deque[str] = deque(tid for tid in topic_ids if tid in cat)
    prerequisites: list[str] = []

    while queue:
        current = queue.popleft()
        entry = cat.get(current)
        if entry is None:
            continue
        reqs = entry.requer if isinstance(entry, TopicInfo) else entry.get("requer", [])
        for req in reqs:
            if req not in cat or req in visited:
                continue
            visited.add(req)
            if req not in requested:
                prerequisites.append(req)
            queue.append(req)

    return prerequisites


def detect_topics(
    description: str,
    llm_caller: Callable[[str], str] | None = None,
    *,
    hybrid: bool = False,
    catalog: dict[str, dict] | None = None,
) -> list[str]:
    """Detecta IDs de tópicos a partir de uma descrição em linguagem natural.

    - Por padrão, busca por palavras-chave e recorre ao LLM caso nenhuma seja encontrada.
    - Com `hybrid=True`, também consulta o LLM (quando fornecido) para capturar tópicos
      implícitos não citados literalmente por palavra-chave.
    """
    cat = catalog if catalog is not None else load_topics_raw()
    normalized = normalize_text(description)

    ids = [
        tid
        for tid, entry in cat.items()
        if any(
            re.search(r"\b" + re.escape(normalize_text(kw)) + r"(?:s|es)?\b", normalized)
            for kw in entry.get("palavras", [])
        )
    ]

    should_call_llm = llm_caller is not None and (not ids or hybrid)
    if should_call_llm and llm_caller is not None:
        if not ids:
            logger.info("Nenhuma palavra-chave reconhecida; consultando LLM para detectar tópicos.")
        else:
            logger.info("Modo híbrido ativo; refinando tópicos com auxílio do LLM.")

        catalogue_lines = "\n".join(
            f"- {tid}: {entry['titulo']}" for tid, entry in cat.items()
        )
        prompt = (
            "Quais tópicos do catálogo o pedido abaixo exige? "
            "Responda SOMENTE com uma lista JSON de ids.\n"
            f"{catalogue_lines}\n\nPEDIDO: {description}"
        )
        try:
            response = llm_caller(prompt)
            match = re.search(r"\[.*?\]", response, re.DOTALL)
            if match:
                for tid in json.loads(match.group(0)):
                    if tid in cat and tid not in ids:
                        ids.append(tid)
        except Exception as err:  # noqa: BLE001
            logger.warning(
                "LLM não auxiliou na detecção de tópicos (%s); mantendo palavras-chave.",
                type(err).__name__,
            )

    return ids


# Alias de compatibilidade com código legado
TOPICOS: dict[str, dict] = load_topics_raw()
detectar_topicos = detect_topics
