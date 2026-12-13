"""Análise estática de conformidade do esqueleto (shell.kt), preservação de main e checagem de println."""

from __future__ import annotations

import re
from dataclasses import dataclass

from forja.models import SkeletonCheckResult

MAIN_FUN_RE = re.compile(r"^\s*fun\s+main\s*\(", re.MULTILINE)

_METHOD_DECL_RE = re.compile(
    r"^(?P<modifiers>(?:(?:public|private|protected|internal|open|final|abstract|override|suspend|inline|operator|infix|tailrec|external)\s+)*)"
    r"fun\s+(?:<[^>]+>\s+)?"
    r"(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*\(",
)

_INIT_DECL_RE = re.compile(r"^init\s*(?=\{|$)")

_DOMAIN_PRINT_RE = re.compile(r"\b(?:println|print)\s*\(")

_TODO_CALL_RE = re.compile(r"^TODO\s*\(.*\)\s*$", re.DOTALL)


@dataclass(frozen=True)
class MethodInfo:
    """Representa um método ou bloco init extraído das classes de domínio."""

    name: str
    raw_code: str
    clean_body: str
    is_abstract: bool = False
    is_init: bool = False
    is_expression_body: bool = False


def strip_comments_and_strings(code: str) -> str:
    """Substitui comentários (// e /* ... */ aninhados) e literais de string/char por espaços,
    preservando quebras de linha e índices de caracteres para contagem precisa de chaves."""
    out: list[str] = []
    n = len(code)
    i = 0

    while i < n:
        ch = code[i]
        nxt = code[i + 1] if i + 1 < n else ""

        # Comentário de linha //
        if ch == "/" and nxt == "/":
            out.append("  ")
            i += 2
            while i < n and code[i] != "\n":
                out.append(" ")
                i += 1
            continue

        # Comentário de bloco /* ... */ (Kotlin suporta aninhamento)
        if ch == "/" and nxt == "*":
            depth = 1
            out.append("  ")
            i += 2
            while i < n and depth > 0:
                if code[i] == "/" and i + 1 < n and code[i + 1] == "*":
                    depth += 1
                    out.append("  ")
                    i += 2
                elif code[i] == "*" and i + 1 < n and code[i + 1] == "/":
                    depth -= 1
                    out.append("  ")
                    i += 2
                else:
                    out.append("\n" if code[i] == "\n" else " ")
                    i += 1
            continue

        # Triple-quoted string """..."""
        if code[i : i + 3] == '"""':
            out.append("   ")
            i += 3
            while i < n and code[i : i + 3] != '"""':
                out.append("\n" if code[i] == "\n" else " ")
                i += 1
            if i < n:
                out.append("   ")
                i += 3
            continue

        # String regular "..."
        if ch == '"':
            out.append(" ")
            i += 1
            while i < n:
                if code[i] == "\\" and i + 1 < n:
                    out.append("  ")
                    i += 2
                elif code[i] == '"':
                    out.append(" ")
                    i += 1
                    break
                else:
                    out.append("\n" if code[i] == "\n" else " ")
                    i += 1
            continue

        # Char literal '...'
        if ch == "'":
            out.append(" ")
            i += 1
            while i < n:
                if code[i] == "\\" and i + 1 < n:
                    out.append("  ")
                    i += 2
                elif code[i] == "'":
                    out.append(" ")
                    i += 1
                    break
                else:
                    out.append("\n" if code[i] == "\n" else " ")
                    i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out)


def split_domain_and_main(code: str) -> tuple[str, str]:
    """Separa o código Kotlin em (domínio_antes_da_main, bloco_da_main) usando regex ancorado."""
    cleaned = strip_comments_and_strings(code)
    match = MAIN_FUN_RE.search(cleaned)
    if match is None:
        return code, ""
    return code[: match.start()], code[match.start() :]


def preserve_shell_main(solution_code: str, shell_code: str) -> str:
    """Garante que a solução preserve rigorosamente a função `fun main` do esqueleto.

    - Se a solução possui `fun main`, substitui a partir dela pela `fun main` do shell.
    - Se a solução omitiu `fun main`, anexa a `fun main` do shell ao final.
    """
    _, shell_main = split_domain_and_main(shell_code)
    if not shell_main:
        return solution_code

    sol_domain, _ = split_domain_and_main(solution_code)
    return sol_domain.rstrip() + "\n\n" + shell_main.lstrip()


def has_domain_println(code: str) -> bool:
    """Retorna True se houver chamadas `println(` ou `print(` no código de domínio (antes de `fun main`)."""
    if not code:
        return False
    domain, _ = split_domain_and_main(code)
    cleaned_domain = strip_comments_and_strings(domain)
    return bool(_DOMAIN_PRINT_RE.search(cleaned_domain))


def _find_matching_delimiter(text: str, start_idx: int, open_ch: str, close_ch: str) -> int:
    depth = 0
    for idx in range(start_idx, len(text)):
        if text[idx] == open_ch:
            depth += 1
        elif text[idx] == close_ch:
            depth -= 1
            if depth == 0:
                return idx
    return -1


def _strip_comments_keep_strings(code: str) -> str:
    """Remove comentários preservando literais de string (útil para validar TODO(\"...\"))."""
    out: list[str] = []
    n = len(code)
    i = 0

    while i < n:
        ch = code[i]
        nxt = code[i + 1] if i + 1 < n else ""

        if ch == "/" and nxt == "/":
            i += 2
            while i < n and code[i] != "\n":
                i += 1
            continue

        if ch == "/" and nxt == "*":
            depth = 1
            i += 2
            while i < n and depth > 0:
                if code[i] == "/" and i + 1 < n and code[i + 1] == "*":
                    depth += 1
                    i += 2
                elif code[i] == "*" and i + 1 < n and code[i + 1] == "/":
                    depth -= 1
                    i += 2
                else:
                    if code[i] == "\n":
                        out.append("\n")
                    i += 1
            continue

        if code[i : i + 3] == '"""':
            end = code.find('"""', i + 3)
            if end == -1:
                out.append(code[i:])
                break
            out.append(code[i : end + 3])
            i = end + 3
            continue

        if ch == '"':
            start = i
            i += 1
            while i < n:
                if code[i] == "\\" and i + 1 < n:
                    i += 2
                elif code[i] == '"':
                    i += 1
                    break
                else:
                    i += 1
            out.append(code[start:i])
            continue

        if ch == "'":
            start = i
            i += 1
            while i < n:
                if code[i] == "\\" and i + 1 < n:
                    i += 2
                elif code[i] == "'":
                    i += 1
                    break
                else:
                    i += 1
            out.append(code[start:i])
            continue

        out.append(ch)
        i += 1

    return "".join(out)


def analyze_class_methods(code: str) -> list[MethodInfo]:
    """Analisa métodos (com quaisquer modificadores, com ou sem retorno explícito,
    expression body `=` ou bloco `{}`) e blocos `init { ... }` declarados antes de `fun main`."""
    domain, _ = split_domain_and_main(code)
    masked = strip_comments_and_strings(domain)
    lines = domain.splitlines(keepends=True)
    masked_lines = masked.splitlines(keepends=True)

    # Calcula offset inicial de cada linha
    line_offsets: list[int] = []
    pos = 0
    for line in lines:
        line_offsets.append(pos)
        pos += len(line)

    methods: list[MethodInfo] = []
    idx = 0
    total_lines = len(lines)

    while idx < total_lines:
        stripped_masked = masked_lines[idx].lstrip()
        leading_spaces = len(masked_lines[idx]) - len(stripped_masked)
        line_start = line_offsets[idx] + leading_spaces

        # Verifica bloco init { ... }
        if _INIT_DECL_RE.match(stripped_masked):
            brace_pos = masked.find("{", line_start)
            if brace_pos != -1:
                end_brace = _find_matching_delimiter(masked, brace_pos, "{", "}")
                if end_brace != -1:
                    raw_block = domain[line_start : end_brace + 1]
                    inner_raw = domain[brace_pos + 1 : end_brace]
                    clean_inner = _strip_comments_keep_strings(inner_raw).strip()
                    methods.append(
                        MethodInfo(
                            name="init",
                            raw_code=raw_block,
                            clean_body=clean_inner,
                            is_init=True,
                        )
                    )
                    # Avança idx até após end_brace
                    while idx < total_lines and line_offsets[idx] + len(lines[idx]) <= end_brace:
                        idx += 1
                    idx += 1
                    continue

        match = _METHOD_DECL_RE.match(stripped_masked)
        if not match:
            idx += 1
            continue

        modifiers = match.group("modifiers").split()
        name = match.group("name")
        is_abstract = "abstract" in modifiers

        paren_open = masked.find("(", line_start)
        if paren_open == -1:
            idx += 1
            continue

        paren_close = _find_matching_delimiter(masked, paren_open, "(", ")")
        if paren_close == -1:
            idx += 1
            continue

        # Procura o corpo após ')' — pode ser '{', '=', ou fim de assinatura (interface/abstract)
        scan = paren_close + 1
        found_kind: str | None = None
        body_start = -1
        while scan < len(masked):
            ch = masked[scan]
            if ch == "{":
                found_kind = "block"
                body_start = scan
                break
            if ch == "=":
                found_kind = "expr"
                body_start = scan
                break
            if ch == "\n":
                # Checa se a próxima linha não-vazia continua a assinatura (tipo de retorno / '{' / '=')
                look = scan + 1
                while look < len(masked) and masked[look] in " \t\r\n":
                    look += 1
                if look < len(masked) and masked[look] in "{=:":
                    scan = look
                    continue
                break
            scan += 1

        if found_kind is None:
            # Método abstrato ou de interface sem corpo
            methods.append(
                MethodInfo(
                    name=name,
                    raw_code=domain[line_start:scan].strip(),
                    clean_body="",
                    is_abstract=True,
                )
            )
            while idx < total_lines and line_offsets[idx] + len(lines[idx]) <= scan:
                idx += 1
            idx += 1
            continue

        if found_kind == "block":
            end_brace = _find_matching_delimiter(masked, body_start, "{", "}")
            if end_brace == -1:
                idx += 1
                continue
            raw_code = domain[line_start : end_brace + 1]
            inner_raw = domain[body_start + 1 : end_brace]
            clean_inner = _strip_comments_keep_strings(inner_raw).strip()
            methods.append(
                MethodInfo(
                    name=name,
                    raw_code=raw_code,
                    clean_body=clean_inner,
                    is_abstract=is_abstract,
                )
            )
            while idx < total_lines and line_offsets[idx] + len(lines[idx]) <= end_brace:
                idx += 1
            idx += 1
            continue

        # Expression body: `fun foo(): Int = ...`
        # Encerra no fim da expressão (próxima quebra de linha com parênteses/chaves balanceados)
        expr_end = body_start + 1
        p_depth = 0
        b_depth = 0
        while expr_end < len(masked):
            c = masked[expr_end]
            if c == "(":
                p_depth += 1
            elif c == ")":
                p_depth = max(0, p_depth - 1)
            elif c == "{":
                b_depth += 1
            elif c == "}":
                if b_depth == 0:
                    break
                b_depth -= 1
            elif c == "\n" and p_depth == 0 and b_depth == 0:
                break
            expr_end += 1

        raw_code = domain[line_start:expr_end].strip()
        expr_raw = domain[body_start + 1 : expr_end]
        clean_expr = _strip_comments_keep_strings(expr_raw).strip()
        methods.append(
            MethodInfo(
                name=name,
                raw_code=raw_code,
                clean_body=clean_expr,
                is_abstract=is_abstract,
                is_expression_body=True,
            )
        )
        while idx < total_lines and line_offsets[idx] + len(lines[idx]) < expr_end:
            idx += 1
        idx += 1

    return methods


def _is_strictly_todo(clean_body: str) -> bool:
    """Verifica se o corpo (sem comentários) consiste estritamente em uma chamada TODO(...)."""
    body = clean_body.strip().rstrip(";").strip()
    if not body:
        return False
    if not body.startswith("TODO"):
        return False
    open_paren = body.find("(")
    if open_paren == -1:
        return False
    if body[:open_paren].strip() != "TODO":
        return False
    close_paren = _find_matching_delimiter(
        strip_comments_and_strings(body), open_paren, "(", ")"
    )
    if close_paren == -1:
        return False
    # Nada pode existir após o parêntese de fechamento do TODO(...)
    trailing = body[close_paren + 1 :].strip().rstrip(";").strip()
    return trailing == ""


def check_skeleton_compliance(shell_code: str) -> SkeletonCheckResult:
    """Valida se `shell.kt` atende integralmente às regras de esqueleto do Forja:
    1. Possui função `fun main` implementada.
    2. Contém `TODO(...)` nos métodos concretos das classes de domínio (e nada de lógica real).
    3. Blocos `init` não contêm lógica pronta (apenas comentário `// TODO` ou `TODO(...)`).
    4. Não há chamadas `println(` / `print(` nas classes de domínio.
    """
    violations: list[str] = []
    _, main_part = split_domain_and_main(shell_code)
    has_main = bool(main_part)
    if not has_main:
        violations.append("Função 'fun main' não encontrada no esqueleto.")

    if "TODO" not in shell_code:
        msg = (
            "O shell.kt entregue não é um esqueleto: não contém nenhum TODO. "
            "Os métodos das classes devem ter apenas TODO(\"...\") no corpo; só a função main fica completa."
        )
        return SkeletonCheckResult(
            valid=False,
            message=msg,
            violations=[*violations, "Nenhum TODO encontrado no esqueleto."],
            has_domain_println=has_domain_println(shell_code),
            has_main=has_main,
        )

    methods = analyze_class_methods(shell_code)
    for method in methods:
        if method.is_abstract:
            continue
        if method.is_init:
            # Em blocos init, aceita corpo vazio (apenas comentário // TODO) ou TODO(...)
            if method.clean_body and not _is_strictly_todo(method.clean_body):
                violations.append(
                    "Bloco 'init' contém lógica pronta (use apenas '// TODO: ...' ou TODO(\"...\"))."
                )
        else:
            if not _is_strictly_todo(method.clean_body):
                violations.append(
                    f"Método '{method.name}' contém implementação pronta ou corpo fora do padrão estrito TODO(\"...\")."
                )

    domain_print = has_domain_println(shell_code)
    if domain_print:
        violations.append(
            "Chamada 'print'/'println' detectada nas classes de domínio (apenas a função main pode imprimir)."
        )

    if violations:
        msg = (
            "Violação das regras de esqueleto (shell.kt):\n"
            + "\n".join(f"  * {v}" for v in violations)
            + "\nDiagnóstico: Nas classes do esqueleto para os alunos, nenhum método ou bloco init deve vir "
            "com implementação pronta nem imprimir no console. Todos os métodos concretos das classes devem "
            "conter estritamente TODO(\"...\") em seu corpo; apenas a função main deve permanecer implementada."
        )
        return SkeletonCheckResult(
            valid=False,
            message=msg,
            violations=violations,
            has_domain_println=domain_print,
            has_main=has_main,
        )

    return SkeletonCheckResult(
        valid=True,
        message="Esqueleto conforme: todos os métodos das classes contêm estritamente TODO e não há prints no domínio.",
        violations=[],
        has_domain_println=False,
        has_main=True,
    )


# Aliases de compatibilidade
def analisar_metodos_classes(codigo: str) -> list[tuple[str, str]]:
    return [(m.name, m.raw_code) for m in analyze_class_methods(codigo)]


def verificar_conformidade_esqueleto(shell_codigo: str) -> tuple[bool, str]:
    res = check_skeleton_compliance(shell_codigo)
    return res.valid, res.message
