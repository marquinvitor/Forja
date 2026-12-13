"""Validação estrutural do README.md (front matter, seções obrigatórias, Mermaid e quantidade de testes)."""

from __future__ import annotations

import re

from forja.models import ReadmeLintResult
from forja.validation.parser import extract_readme_tests

REQUIRED_SECTIONS: tuple[str, ...] = ("Intro", "Regras", "Diagrama", "Guide", "Shell")

_FRONT_MATTER_RE = re.compile(r"\A---\s*\n(?P<body>.*?)\n---\s*(?:\n|\Z)", re.DOTALL)
_MERMAID_BLOCK_RE = re.compile(r"```mermaid[ \t]*\n(?P<body>.*?)```", re.DOTALL)
_MERMAID_DIRECTIVES = (
    "classDiagram",
    "flowchart",
    "graph ",
    "sequenceDiagram",
    "stateDiagram",
    "erDiagram",
)


def _has_section(readme: str, section_name: str) -> bool:
    pattern = re.compile(rf"^\s*##\s+{re.escape(section_name)}\b", re.MULTILINE | re.IGNORECASE)
    return bool(pattern.search(readme))


def _has_valid_mermaid(readme: str) -> bool:
    for match in _MERMAID_BLOCK_RE.finditer(readme):
        body = match.group("body").strip()
        if any(directive in body for directive in _MERMAID_DIRECTIVES):
            return True
    return False


def lint_readme(readme: str, min_tests: int = 5) -> ReadmeLintResult:
    """Verifica conformidade estrutural do README.md com o padrão do repositório arcade."""
    issues: list[str] = []

    fm_match = _FRONT_MATTER_RE.match(readme)
    has_front_matter = bool(fm_match and fm_match.group("body").strip())
    if not has_front_matter:
        issues.append("Front matter YAML ausente ou vazio no início do README.md (esperado bloco '--- ... ---').")

    missing_sections = [sec for sec in REQUIRED_SECTIONS if not _has_section(readme, sec)]
    if missing_sections:
        issues.append(
            "Seções obrigatórias ausentes no README.md: "
            + ", ".join(f"'## {sec}'" for sec in missing_sections)
            + "."
        )

    has_mermaid = _has_valid_mermaid(readme)
    if not has_mermaid:
        issues.append(
            "Diagrama Mermaid ausente ou inválido no README.md (esperado bloco ```mermaid com classDiagram)."
        )

    tests = extract_readme_tests(readme)
    test_count = len(tests)
    if test_count < min_tests:
        issues.append(
            f"Quantidade insuficiente de casos de teste no README.md: encontrados {test_count}, mínimo exigido {min_tests}."
        )

    return ReadmeLintResult(
        valid=len(issues) == 0,
        has_front_matter=has_front_matter,
        missing_sections=missing_sections,
        has_mermaid=has_mermaid,
        test_count=test_count,
        min_tests=min_tests,
        issues=issues,
    )
