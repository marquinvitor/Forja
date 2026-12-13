"""Leitura de exemplos do repositório arcade e gerenciamento do cache data/padroes.json."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Callable

from forja.config import find_project_root
from forja.topics import (
    detect_topics,
    load_topics_raw,
    normalize_text,
    resolve_prerequisites,
)

logger = logging.getLogger(__name__)

REGRA_BASE = (
    "REGRA GERAL DO REPOSITÓRIO: as classes de domínio nunca imprimem nada; devolvem o resultado "
    "(boolean, enum, null ou exceção, conforme o tópico). O Shell lê os comandos, ecoa '$comando', "
    "chama o domínio e escreve as mensagens 'fail: ...'. Os testes verificam só o comportamento "
    "observável pelo Shell, incluindo falhas e estado preservado."
)

ORDEM_LINGUAGENS = [".kt", ".java", ".ts", ".py"]
SUFIXOS_CODIGO = set(ORDEM_LINGUAGENS)
DICAS_SOLUCAO = ("solution", "solucao", "gabarito", "shell", "main")


def default_patterns_path() -> Path:
    return find_project_root() / "data" / "padroes.json"


def locate_question(repo_path: str | Path, slug: str) -> Path | None:
    """Localiza a pasta de uma questão no repositório arcade.

    Prioriza:
    1. Correspondência exata do nome normalizado.
    2. Correspondência por token separado por '-', '_' ou espaço (ex.: '010-animal').
    3. Substring como fallback.
    """
    base = Path(repo_path).expanduser()
    if not base.exists() or not base.is_dir():
        logger.warning(
            "Diretório do repositório arcade não encontrado: '%s'. "
            "Configure CAMINHO_REPO no .env para habilitar exemplos reais.",
            base,
        )
        return None

    target = normalize_text(slug)
    candidates = [
        d
        for d in sorted(base.iterdir())
        if d.is_dir() and not d.name.startswith("+") and (d / "README.md").exists()
    ]

    # 1. Match exato
    for folder in candidates:
        if normalize_text(folder.name) == target:
            return folder

    # 2. Match por token (ex.: 012-motoca, 05_agenda)
    token_re = re.compile(rf"(?:^|[-_\s]){re.escape(target)}(?:$|[-_\s])")
    for folder in candidates:
        if token_re.search(normalize_text(folder.name)):
            return folder

    # 3. Fallback por substring
    for folder in candidates:
        if target in normalize_text(folder.name):
            return folder

    return None


def clean_readme(text: str) -> str:
    """Remove elementos visuais irrelevantes (mermaid, imagens, comentários) e extrai o resumo."""
    summary = ""
    match = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    if match:
        lines = [
            line.strip()
            for line in match.group(1).splitlines()
            if line.strip().startswith("-")
        ]
        summary = "\n".join(lines) + "\n\n"
        text = text[match.end() :]

    text = re.sub(r"```mermaid.*?```", "", text, flags=re.DOTALL)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return (summary + text).strip()


def read_example(folder: Path, readme_limit: int = 2200, code_limit: int = 1200) -> str:
    """Lê o README limpo, tests.toml legado (se existir) e a solução de referência prioritária."""
    readme = clean_readme((folder / "README.md").read_text(encoding="utf-8"))
    parts = [f"--- README (resumo, enunciado, regras e testes) ---\n{readme[:readme_limit]}"]

    tests_toml = folder / "tests.toml"
    if tests_toml.exists():
        parts.append(f"--- TESTES ---\n{tests_toml.read_text(encoding='utf-8')[:600]}")

    src_root = folder / "src" if (folder / "src").is_dir() else folder
    code_files = [
        f
        for f in src_root.rglob("*")
        if f.is_file() and f.suffix in SUFIXOS_CODIGO
    ]
    code_files.sort(
        key=lambda f: (
            ORDEM_LINGUAGENS.index(f.suffix),
            not any(hint in f.name.lower() for hint in DICAS_SOLUCAO),
        )
    )
    if code_files:
        chosen = code_files[0]
        parts.append(
            f"--- SOLUÇÃO DE REFERÊNCIA ({chosen.parent.name}/{chosen.name}) ---\n"
            f"{chosen.read_text(encoding='utf-8')[:code_limit]}"
        )
    return "\n\n".join(parts)


def load_patterns_cache(patterns_file: Path | str | None = None) -> dict[str, str]:
    """Lê o cache de padrões pedagógicos de data/padroes.json."""
    path = Path(patterns_file) if patterns_file is not None else default_patterns_path()
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save_patterns_cache(cache: dict[str, str], patterns_file: Path | str | None = None) -> None:
    """Salva o cache de padrões pedagógicos em data/padroes.json."""
    path = Path(patterns_file) if patterns_file is not None else default_patterns_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def get_pattern(
    topic_id: str,
    slug: str,
    example_text: str,
    llm_caller: Callable[[str], str] | None = None,
    *,
    patterns_file: Path | str | None = None,
    catalog: dict[str, dict] | None = None,
) -> str:
    """Obtém o resumo de como o tópico foi aplicado na questão, usando cache em data/padroes.json."""
    key = f"{topic_id}/{slug}"
    cache = load_patterns_cache(patterns_file)
    if cache.get(key):
        return cache[key]
    if llm_caller is None:
        return ""

    cat = catalog if catalog is not None else load_topics_raw()
    topic_title = cat[topic_id]["titulo"]
    logger.info(
        "Resumindo exemplo '%s' (%s); resultado será salvo em cache.",
        slug,
        topic_title,
    )

    prompt = (
        "Você analisa uma questão de POO de um repositório didático.\n"
        f"Tópico a observar: {topic_title}.\n\n"
        "Descreva em NO MÁXIMO 6 linhas curtas COMO esse tópico foi aplicado NESTA questão:\n"
        "1) atributos/estruturas usados e se são privados;\n"
        "2) qual método guarda a regra e o que ele retorna;\n"
        "3) como as falhas são comunicadas;\n"
        "4) o que a interface (Shell ou laço do main) faz;\n"
        "5) o que os testes verificam.\n"
        "Seja específico a esta questão, sem teoria genérica. Responda só com as linhas.\n\n"
        f"{example_text}"
    )
    pattern = llm_caller(prompt).strip()[:900]
    if pattern:
        cache[key] = pattern
        save_patterns_cache(cache, patterns_file)
    else:
        logger.warning(
            "Resposta vazia do modelo LLM ao resumir o exemplo '%s'. "
            "Verifique a chave de API e o modelo configurado.",
            slug,
        )
    return pattern


def prepare_context(
    description: str,
    repo_path: str | Path,
    llm_caller: Callable[[str], str] | None = None,
    *,
    topics: list[str] | None = None,
    max_chars: int = 6000,
    hybrid_detection: bool = False,
    patterns_file: Path | str | None = None,
    catalog: dict[str, dict] | None = None,
) -> tuple[list[str], str]:
    """Prepara a lista de tópicos selecionados e o texto de contexto com exemplos/padrões.

    - Tópicos pedidos: padrão + exemplo completo (enquanto couber em `max_chars`).
    - Pré-requisitos transitivos: apenas o padrão.
    - Caso o repositório local não exista, ainda utiliza os padrões cacheados em data/padroes.json.
    """
    cat = catalog if catalog is not None else load_topics_raw()
    detected = topics if topics is not None else detect_topics(
        description, llm_caller, hybrid=hybrid_detection, catalog=cat
    )
    selected = [tid for tid in detected if tid in cat]
    if not selected:
        raise ValueError(
            "Nenhum tópico reconhecido. Passe topics=[...] ou use palavras do vocabulário."
        )

    prereqs = resolve_prerequisites(selected, cat)
    repo_base = Path(repo_path).expanduser()
    repo_available = repo_base.exists() and repo_base.is_dir()
    cache = load_patterns_cache(patterns_file)

    if not repo_available:
        logger.warning(
            "Repositório arcade indisponível em '%s'. Usando apenas cache de padrões.",
            repo_base,
        )

    def _find_example(topic_id: str) -> tuple[str | None, Path | None]:
        if repo_available:
            for slug in cat[topic_id].get("exemplos", []):
                folder = locate_question(repo_base, slug)
                if folder is not None:
                    return slug, folder
        # Fallback para padrão já salvo em cache mesmo sem repo local
        for slug in cat[topic_id].get("exemplos", []):
            if cache.get(f"{topic_id}/{slug}"):
                return slug, None
        logger.warning("Nenhuma questão ou padrão em cache encontrado para o tópico '%s'.", topic_id)
        return None, None

    pattern_blocks: list[str] = []
    example_blocks: list[str] = []

    for topic_id in selected + prereqs:
        slug, folder = _find_example(topic_id)
        if slug is None:
            continue
        example_text = read_example(folder) if folder is not None else ""
        pattern = get_pattern(
            topic_id,
            slug,
            example_text,
            llm_caller,
            patterns_file=patterns_file,
            catalog=cat,
        )
        header = f"### {cat[topic_id]['titulo']} — exemplo do repositório: {slug}"
        pattern_blocks.append(
            f"{header}\nComo foi aplicado:\n{pattern or '(sem resumo; veja o exemplo)'}"
        )
        if topic_id in selected and example_text:
            example_blocks.append(f"{header}\n{example_text}")

    distribution = (
        "DISTRIBUIÇÃO: antes de escrever, decida qual classe da nova questão recebe qual tópico "
        f"({', '.join(cat[t]['titulo'] for t in selected)}). Todo tópico pedido precisa aparecer "
        "em pelo menos uma classe, aplicado do mesmo modo que nos exemplos. Não copie o domínio dos "
        "exemplos; copie a FORMA de aplicar o conceito."
    )

    context = (
        REGRA_BASE
        + "\n\n=== COMO O PROFESSOR APLICOU CADA TÓPICO ===\n"
        + "\n\n".join(pattern_blocks)
        + "\n\n"
        + distribution
    )

    extras: list[str] = []
    for block in example_blocks:
        if len(context) + sum(len(x) for x in extras) + len(block) <= max_chars:
            extras.append(block)
    if extras:
        context += "\n\n=== EXEMPLOS COMPLETOS ===\n" + "\n\n".join(extras)

    return selected, context


# Aliases de compatibilidade
localizar_questao = locate_question
ler_exemplo = read_example
obter_padrao = get_pattern


def preparar(
    descricao: str,
    caminho_repo: str | Path,
    chamar_llm: Callable[[str], str] | None = None,
    topicos: list[str] | None = None,
    max_chars: int = 6000,
) -> tuple[list[str], str]:
    """Wrapper de compatibilidade com a assinatura original de topicos_poo.preparar."""
    return prepare_context(
        description=descricao,
        repo_path=caminho_repo,
        llm_caller=chamar_llm,
        topics=topicos,
        max_chars=max_chars,
    )
