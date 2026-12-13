"""Salvamento e carregamento de artefatos, diagnósticos e metadados de execução."""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from forja.models import ArtifactPaths, QuestionArtifacts, RunReport

logger = logging.getLogger(__name__)


def sanitize_question_name(name: str, default: str = "questao") -> str:
    """Sanitiza o nome da pasta de saída, prevenindo path traversal e caracteres inválidos."""
    cleaned = name.strip()
    if not cleaned:
        return default

    # Remove separadores de caminho e referências de subida de diretório
    cleaned = cleaned.replace("\\", "/").split("/")[-1]
    cleaned = unicodedata.normalize("NFD", cleaned)
    cleaned = "".join(ch for ch in cleaned if unicodedata.category(ch) != "Mn")
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", cleaned)
    cleaned = cleaned.strip("._-")
    cleaned = re.sub(r"_{2,}", "_", cleaned)

    if not cleaned or cleaned in {".", ".."}:
        return default
    return cleaned


def save_metadata(folder: Path, report: RunReport) -> Path:
    """Salva `metadata.json` com métricas, modelos, custos e status de validação."""
    metadata_path = folder / "metadata.json"
    payload = report.model_dump(mode="json")
    payload["saved_at"] = datetime.now(timezone.utc).isoformat()
    metadata_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return metadata_path


def save_question(
    output_dir: str | Path,
    name: str,
    readme: str,
    solution: str,
    skeleton: str = "",
    prompt: str = "",
    *,
    diagnostic: str = "",
    report: RunReport | None = None,
    sanitize_name: bool = True,
) -> ArtifactPaths:
    """Salva a estrutura completa da questão (`README.md`, `src/kt/main.kt`, `src/kt/shell.kt`,
    `assets/`, `prompt.txt`, `diagnostico_final.txt` e `metadata.json`)."""
    safe_name = sanitize_question_name(name) if sanitize_name else name
    base_dir = Path(output_dir).expanduser().resolve()
    folder = (base_dir / safe_name).resolve()

    # Garantia extra contra path traversal
    if base_dir not in folder.parents and folder != base_dir:
        raise ValueError(f"Nome de questão inválido (fora de output_dir): '{name}'")

    (folder / "assets").mkdir(parents=True, exist_ok=True)
    (folder / "src" / "kt").mkdir(parents=True, exist_ok=True)

    readme_path = folder / "README.md"
    main_path = folder / "src" / "kt" / "main.kt"
    shell_path = folder / "src" / "kt" / "shell.kt"

    readme_path.write_text(readme, encoding="utf-8")
    if solution:
        main_path.write_text(solution, encoding="utf-8")
    if skeleton:
        shell_path.write_text(skeleton, encoding="utf-8")

    prompt_path: Path | None = None
    if prompt:
        prompt_path = folder / "prompt.txt"
        prompt_path.write_text(prompt, encoding="utf-8")

    diag_path: Path | None = None
    if diagnostic:
        diag_path = folder / "diagnostico_final.txt"
        diag_path.write_text(diagnostic, encoding="utf-8")

    paths = ArtifactPaths(
        folder=folder,
        readme=readme_path,
        shell_kt=shell_path,
        main_kt=main_path,
        prompt_txt=prompt_path,
        diagnostic_txt=diag_path,
    )

    if report is not None:
        report.paths = paths
        metadata_path = save_metadata(folder, report)
        paths.metadata_json = metadata_path
        report.paths = paths

    logger.info("Questão salva em: %s", folder)
    return paths


def load_question(folder: str | Path) -> QuestionArtifacts:
    """Carrega os artefatos de uma pasta de questão existente no disco."""
    base = Path(folder).expanduser().resolve()
    if not base.exists() or not base.is_dir():
        raise FileNotFoundError(f"Pasta de questão não encontrada: '{base}'")

    readme_path = base / "README.md"
    shell_path = base / "src" / "kt" / "shell.kt"
    main_path = base / "src" / "kt" / "main.kt"
    prompt_path = base / "prompt.txt"

    return QuestionArtifacts(
        name=base.name,
        readme=readme_path.read_text(encoding="utf-8") if readme_path.exists() else "",
        shell_kt=shell_path.read_text(encoding="utf-8") if shell_path.exists() else "",
        main_kt=main_path.read_text(encoding="utf-8") if main_path.exists() else "",
        prompt=prompt_path.read_text(encoding="utf-8").strip() if prompt_path.exists() else "",
    )


# Alias de compatibilidade
def salvar_questao(
    output_dir: str | Path,
    nome: str,
    readme: str,
    solucao: str,
    esqueleto: str = "",
    prompt: str = "",
) -> ArtifactPaths:
    return save_question(
        output_dir=output_dir,
        name=nome,
        readme=readme,
        solution=solucao,
        skeleton=esqueleto,
        prompt=prompt,
    )
