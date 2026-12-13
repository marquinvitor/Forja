"""Rotas de API para biblioteca de questões, validação offline, geração e reexecução de auditoria."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse, StreamingResponse
from starlette.routing import Route

from forja.config import load_settings
from forja.pipeline import ForjaPipeline
from forja.storage import load_question, sanitize_question_name
from forja.validation.kotlin_runner import format_validation_report
from forja.validation.parser import extract_readme_tests
from forja.validation.readme_lint import lint_readme
from forja.validation.skeleton import check_skeleton_compliance, has_domain_println
from forja.web.jobs import job_manager


def _resolve_question_dir(output_dir: Path, name: str) -> Path | None:
    """Resolve com segurança uma pasta dentro de output_dir, bloqueando path traversal."""
    base = output_dir.expanduser().resolve()
    candidate = (base / name).resolve()
    if base not in candidate.parents:
        return None
    if not candidate.exists() or not candidate.is_dir():
        return None
    return candidate


def _summarize_question(folder: Path, min_tests: int) -> dict[str, Any]:
    readme_path = folder / "README.md"
    shell_path = folder / "src" / "kt" / "shell.kt"
    main_path = folder / "src" / "kt" / "main.kt"
    diag_path = folder / "diagnostico_final.txt"
    meta_path = folder / "metadata.json"
    prompt_path = folder / "prompt.txt"

    readme_text = readme_path.read_text(encoding="utf-8") if readme_path.exists() else ""
    prompt_text = prompt_path.read_text(encoding="utf-8").strip() if prompt_path.exists() else ""
    diag_text = diag_path.read_text(encoding="utf-8").strip() if diag_path.exists() else ""

    metadata: dict[str, Any] = {}
    if meta_path.exists():
        try:
            metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            metadata = {}

    tests = extract_readme_tests(readme_text) if readme_text else []

    if "approved" in metadata:
        status = "approved" if metadata["approved"] else "failed"
    elif diag_text:
        status = "failed"
    elif main_path.exists() and shell_path.exists() and readme_path.exists():
        status = "approved"
    else:
        status = "pending"

    # Extrai título legível do primeiro '# ...' do README
    title = folder.name
    for line in readme_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            title = stripped[2:].strip()
            break

    mtime = max(
        (p.stat().st_mtime for p in (readme_path, shell_path, main_path, meta_path) if p.exists()),
        default=folder.stat().st_mtime,
    )

    return {
        "name": folder.name,
        "title": title,
        "status": status,
        "test_count": len(tests),
        "min_tests": min_tests,
        "has_readme": readme_path.exists(),
        "has_shell": shell_path.exists(),
        "has_main": main_path.exists(),
        "has_diagnostic": bool(diag_text),
        "prompt": prompt_text,
        "updated_at": mtime,
        "attempts_used": metadata.get("attempts_used"),
        "cost_usd": (metadata.get("costs") or {}).get("cost_usd"),
        "topics": metadata.get("topics") or [],
    }


async def list_questions(request: Request) -> JSONResponse:
    settings = load_settings()
    base = settings.output_dir.expanduser()
    items: list[dict[str, Any]] = []

    if base.exists() and base.is_dir():
        for child in sorted(base.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            if (child / "README.md").exists() or (child / "src" / "kt").is_dir():
                items.append(_summarize_question(child, settings.min_test_cases))

    items.sort(key=lambda item: item["updated_at"], reverse=True)
    return JSONResponse({"output_dir": str(base), "questions": items})


async def get_question_detail(request: Request) -> JSONResponse:
    name = request.path_params["name"]
    settings = load_settings()
    folder = _resolve_question_dir(settings.output_dir, name)
    if folder is None:
        return JSONResponse({"error": f"Questão '{name}' não encontrada."}, status_code=404)

    artifacts = load_question(folder)
    diag_path = folder / "diagnostico_final.txt"
    meta_path = folder / "metadata.json"

    diagnostic = diag_path.read_text(encoding="utf-8") if diag_path.exists() else ""
    metadata: dict[str, Any] | None = None
    if meta_path.exists():
        try:
            metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            metadata = None

    readme_lint = lint_readme(artifacts.readme, min_tests=settings.min_test_cases) if artifacts.readme else None
    skeleton_check = check_skeleton_compliance(artifacts.shell_kt) if artifacts.shell_kt else None
    main_has_print = has_domain_println(artifacts.main_kt) if artifacts.main_kt else False

    summary = _summarize_question(folder, settings.min_test_cases)

    return JSONResponse(
        {
            **summary,
            "readme": artifacts.readme,
            "shell_kt": artifacts.shell_kt,
            "main_kt": artifacts.main_kt,
            "diagnostic": diagnostic,
            "metadata": metadata,
            "checks": {
                "readme_lint": readme_lint.model_dump() if readme_lint else None,
                "skeleton_check": skeleton_check.model_dump() if skeleton_check else None,
                "main_has_domain_println": main_has_print,
            },
        }
    )


async def update_question_files(request: Request) -> JSONResponse:
    """Permite ao professor salvar edições manuais em README.md, shell.kt ou prompt.txt."""
    name = request.path_params["name"]
    settings = load_settings()
    folder = _resolve_question_dir(settings.output_dir, name)
    if folder is None:
        return JSONResponse({"error": f"Questão '{name}' não encontrada."}, status_code=404)

    payload = await request.json()
    if "readme" in payload and isinstance(payload["readme"], str):
        (folder / "README.md").write_text(payload["readme"], encoding="utf-8")
    if "shell_kt" in payload and isinstance(payload["shell_kt"], str):
        (folder / "src" / "kt").mkdir(parents=True, exist_ok=True)
        (folder / "src" / "kt" / "shell.kt").write_text(payload["shell_kt"], encoding="utf-8")
    if "prompt" in payload and isinstance(payload["prompt"], str):
        (folder / "prompt.txt").write_text(payload["prompt"], encoding="utf-8")

    return await get_question_detail(request)


async def validate_question_endpoint(request: Request) -> JSONResponse:
    """Executa validação offline completa (README + shell.kt + kotlinc + java testes)."""
    name = request.path_params["name"]
    settings = load_settings()
    folder = _resolve_question_dir(settings.output_dir, name)
    if folder is None:
        return JSONResponse({"error": f"Questão '{name}' não encontrada."}, status_code=404)

    pipeline = ForjaPipeline(settings=settings)
    result = await asyncio.to_thread(pipeline.validate_directory, folder)

    main_exec = result["main_execution"]
    shell_compile = result["shell_compile"]
    readme_lint = result["readme_lint"]
    skeleton_check = result["skeleton_check"]

    diag_parts: list[str] = []
    if not readme_lint.valid:
        diag_parts.append("README.md:\n" + "\n".join(f"  * {i}" for i in readme_lint.issues))
    if not skeleton_check.valid:
        diag_parts.append(skeleton_check.message)
    if not shell_compile.success:
        diag_parts.append("Compilação shell.kt:\n" + format_validation_report(shell_compile))
    if result["main_has_domain_println"]:
        diag_parts.append("main.kt contém chamada print/println nas classes de domínio.")
    if not main_exec.success:
        diag_parts.append("Execução main.kt:\n" + format_validation_report(main_exec))

    # Atualiza ou limpa diagnostico_final.txt conforme o resultado da revalidação
    diag_file = folder / "diagnostico_final.txt"
    if result["valid"]:
        if diag_file.exists():
            diag_file.unlink()
    else:
        diag_file.write_text("\n\n".join(diag_parts), encoding="utf-8")

    return JSONResponse(
        {
            "valid": result["valid"],
            "name": result["name"],
            "readme_lint": readme_lint.model_dump(),
            "skeleton_check": skeleton_check.model_dump(),
            "shell_compile": shell_compile.model_dump(),
            "main_has_domain_println": result["main_has_domain_println"],
            "main_execution": main_exec.model_dump(),
            "diagnostic": "\n\n".join(diag_parts),
        }
    )


async def generate_question_endpoint(request: Request) -> JSONResponse:
    """Inicia a geração de uma nova questão em segundo plano."""
    payload = await request.json()
    prompt = str(payload.get("prompt", "")).strip()
    raw_name = str(payload.get("name", "")).strip()

    if not prompt:
        return JSONResponse({"error": "Descreva a questão antes de gerar."}, status_code=400)

    question_name = sanitize_question_name(raw_name, default="questao")
    topics = payload.get("topics")
    if isinstance(topics, list):
        topics = [str(t) for t in topics if str(t).strip()] or None
    else:
        topics = None

    activity_type = str(payload.get("activity_type") or "").strip().upper() or None
    max_attempts_raw = payload.get("max_attempts")
    hybrid = bool(payload.get("hybrid", False))

    settings = load_settings()
    if max_attempts_raw is not None:
        settings.max_attempts = max(1, min(10, int(max_attempts_raw)))
    if activity_type in {"TRAIN", "INFO", "CHALLENGE"}:
        settings.activity_type = activity_type

    # Validação antecipada das chaves configuradas para os 3 modelos
    try:
        for role in ("designer", "specialist", "auditor"):
            settings.resolve_api_key(getattr(settings.models, role).model)
    except ValueError as err:
        return JSONResponse({"error": str(err)}, status_code=400)

    def _worker(emit):
        pipeline = ForjaPipeline(settings=settings, on_event=emit)
        report = pipeline.generate(
            description=prompt,
            question_name=question_name,
            topics=topics,
            output_dir=settings.output_dir,
            activity_type=settings.activity_type,
            hybrid_detection=hybrid,
        )
        return report.model_dump(mode="json")

    job = job_manager.start_job(kind="generate", target=question_name, worker=_worker)
    return JSONResponse({"job_id": job.id, "target": question_name}, status_code=202)


async def fix_question_endpoint(request: Request) -> JSONResponse:
    """Reexecuta o ciclo de auditoria e autocorreção em uma questão já existente."""
    name = request.path_params["name"]
    settings = load_settings()
    folder = _resolve_question_dir(settings.output_dir, name)
    if folder is None:
        return JSONResponse({"error": f"Questão '{name}' não encontrada."}, status_code=404)

    payload: dict[str, Any] = {}
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001
        payload = {}

    max_attempts_raw = payload.get("max_attempts")
    if max_attempts_raw is not None:
        settings.max_attempts = max(1, min(10, int(max_attempts_raw)))

    topics = payload.get("topics")
    if isinstance(topics, list):
        topics = [str(t) for t in topics if str(t).strip()] or None
    else:
        topics = None

    try:
        for role in ("specialist", "auditor"):
            settings.resolve_api_key(getattr(settings.models, role).model)
    except ValueError as err:
        return JSONResponse({"error": str(err)}, status_code=400)

    def _worker(emit):
        pipeline = ForjaPipeline(settings=settings, on_event=emit)
        report = pipeline.fix_directory(folder, topics=topics)
        # Se foi aprovada na reauditoria, remove eventual diagnostico_final.txt antigo
        if report.approved:
            old_diag = folder / "diagnostico_final.txt"
            if old_diag.exists():
                old_diag.unlink()
        return report.model_dump(mode="json")

    job = job_manager.start_job(kind="fix", target=folder.name, worker=_worker)
    return JSONResponse({"job_id": job.id, "target": folder.name}, status_code=202)


async def list_jobs_endpoint(request: Request) -> JSONResponse:
    return JSONResponse({"jobs": job_manager.list_jobs()})


async def get_job_endpoint(request: Request) -> JSONResponse:
    job = job_manager.get_job(request.path_params["job_id"])
    if job is None:
        return JSONResponse({"error": "Execução não encontrada."}, status_code=404)
    return JSONResponse(job.to_dict())


async def stream_job_events(request: Request) -> StreamingResponse:
    job_id = request.path_params["job_id"]
    job = job_manager.get_job(job_id)
    if job is None:
        return StreamingResponse(
            iter([f"data: {json.dumps({'stage': 'error', 'message': 'Execução não encontrada.'})}\n\n"]),
            media_type="text/event-stream",
            status_code=404,
        )

    async def _event_generator():
        history, queue = job_manager.subscribe(job_id)
        try:
            for item in history:
                yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"
                if item.get("stage") in {"done", "error"}:
                    return

            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
                    if event.get("stage") in {"done", "error"}:
                        break
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            job_manager.unsubscribe(job_id, queue)

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


questions_routes = [
    Route("/api/questions", list_questions, methods=["GET"]),
    Route("/api/questions/generate", generate_question_endpoint, methods=["POST"]),
    Route("/api/questions/{name:str}", get_question_detail, methods=["GET"]),
    Route("/api/questions/{name:str}", update_question_files, methods=["PUT"]),
    Route("/api/questions/{name:str}/validate", validate_question_endpoint, methods=["POST"]),
    Route("/api/questions/{name:str}/fix", fix_question_endpoint, methods=["POST"]),
    Route("/api/jobs", list_jobs_endpoint, methods=["GET"]),
    Route("/api/jobs/{job_id:str}", get_job_endpoint, methods=["GET"]),
    Route("/api/jobs/{job_id:str}/events", stream_job_events, methods=["GET"]),
]
