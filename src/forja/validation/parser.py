"""Extração de blocos gerados por agentes, parsing de #TEST_CASE e normalização de saída."""

from __future__ import annotations

import re

from forja.models import TestCase


def strip_markdown_fences(text: str, outer_pair_only: bool = False) -> str:
    """Remove cercas externas (ex.: ```kotlin ... ```) sem corromper blocos internos
    (ex.: ```bash no final de um README)."""
    text = text.strip()
    if not text:
        return ""

    lines = text.splitlines()
    open_re = re.compile(r"^```[a-zA-Z0-9_-]*[ \t]*$")
    close_re = re.compile(r"^```[ \t]*$")

    has_open = bool(open_re.match(lines[0]))
    has_close = len(lines) > 1 and bool(close_re.match(lines[-1]))

    if has_open and has_close:
        inner_fences = sum(1 for line in lines[1:-1] if line.lstrip().startswith("```"))
        if inner_fences % 2 == 0:
            return "\n".join(lines[1:-1]).strip()

    if outer_pair_only:
        return text

    if has_open:
        lines = lines[1:]
    elif has_close:
        total_fences = sum(1 for line in lines if line.lstrip().startswith("```"))
        if total_fences % 2 == 1:
            lines = lines[:-1]

    return "\n".join(lines).strip()


def extract_block(text: str, marker: str, tolerant: bool = True) -> str:
    """Extrai conteúdo entre <<<MARCADOR>>> e <<<END>>>.

    Quando `tolerant=True`, aceita omissão de <<<END>>> cortando no próximo
    marcador <<<...>>> ou ao fim do texto.
    """
    open_tag = f"<<<{marker}>>>"
    start = text.find(open_tag)
    if start == -1:
        return ""

    after_open = start + len(open_tag)
    end = text.find("<<<END>>>", after_open)
    if end != -1:
        raw = text[after_open:end].strip()
        return strip_markdown_fences(raw, outer_pair_only=(marker == "README"))

    if not tolerant:
        return ""

    rest = text[after_open:]
    next_marker = re.search(r"<<<[A-Z_]+>>>", rest)
    if next_marker:
        rest = rest[: next_marker.start()]
    raw = rest.replace("<<<END>>>", "").strip()
    return strip_markdown_fences(raw, outer_pair_only=(marker == "README"))


def extract_code(text: str, marker: str) -> str:
    """Extrai código de um bloco <<<MARCADOR>>>, com fallback para bloco ```kotlin."""
    code = extract_block(text, marker, tolerant=True)
    if code:
        return code

    match = re.search(r"```(?:kotlin|kt)?[ \t]*\n(.*?)```", text, re.DOTALL)
    return match.group(1).strip() if match else ""


def parse_test_cases(text: str) -> list[TestCase]:
    """Faz o parsing de blocos no formato #TEST_CASE com comandos prefixados por '$'."""
    raw_cases: list[dict] = []
    current: dict | None = None

    for line in text.splitlines():
        if line.startswith("#TEST_CASE"):
            if current is not None:
                raw_cases.append(current)
            name = line[len("#TEST_CASE") :].strip() or f"teste{len(raw_cases) + 1}"
            current = {"name": name, "lines": []}
        elif current is not None:
            current["lines"].append(line.rstrip())

    if current is not None:
        raw_cases.append(current)

    tests: list[TestCase] = []
    for case in raw_cases:
        lines = list(case["lines"])
        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop()

        inputs = [line[1:] for line in lines if line.startswith("$")]
        if inputs:
            tests.append(
                TestCase(
                    name=case["name"],
                    input_data="\n".join(inputs) + "\n",
                    expected_output="\n".join(lines),
                )
            )
    return tests


def extract_readme_tests(readme: str) -> list[TestCase]:
    """Extrai todos os casos de teste dos blocos ```bash dentro de um README.md."""
    blocks = re.findall(r"```bash[ \t]*\n(.*?)```", readme, re.DOTALL)
    return parse_test_cases("\n".join(blocks))


def normalize_output(output: str) -> str:
    """Normaliza quebras de linha e espaços à direita para comparação determinística."""
    return "\n".join(line.rstrip() for line in output.strip("\n").splitlines())


def compare_output(expected: str, actual: str) -> bool:
    """Compara saída esperada e obtida após normalização."""
    return normalize_output(expected) == normalize_output(actual)


def add_line_numbers(code: str) -> str:
    """Adiciona numeração de linhas (1-based) ao código para diagnósticos de compilação."""
    lines = code.splitlines()
    width = max(len(str(len(lines))), 2)
    return "\n".join(f"{idx:>{width}} | {line}" for idx, line in enumerate(lines, start=1))


# Aliases de compatibilidade
_limpar_cercas_markdown = strip_markdown_fences
extrair_bloco = extract_block
extrair_codigo = extract_code
_normalizar = normalize_output
comparar_saida = compare_output


def parsear_casos(texto: str) -> list[dict[str, str]]:
    return [tc.to_legacy_dict() for tc in parse_test_cases(texto)]


def extrair_testes_readme(readme: str) -> list[dict[str, str]]:
    return [tc.to_legacy_dict() for tc in extract_readme_tests(readme)]
