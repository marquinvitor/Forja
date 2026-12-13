"""Gerenciador de tarefas assíncronas (geração e reauditoria) com streaming SSE de eventos."""

from __future__ import annotations

import asyncio
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class JobRecord:
    """Estado de uma execução em segundo plano."""

    id: str
    kind: str  # "generate" | "fix"
    target: str
    status: str = "running"  # "running" | "completed" | "failed"
    created_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    events: list[dict[str, Any]] = field(default_factory=list)
    result: dict[str, Any] | None = None
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "target": self.target,
            "status": self.status,
            "created_at": self.created_at,
            "finished_at": self.finished_at,
            "events": list(self.events),
            "result": self.result,
            "error": self.error,
        }


class JobManager:
    """Executa pipelines demorados em threads separadas e transmite eventos via SSE."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, JobRecord] = {}
        self._subscribers: dict[str, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = {}

    def list_jobs(self) -> list[dict[str, Any]]:
        with self._lock:
            items = sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)
            return [j.to_dict() for j in items[:25]]

    def get_job(self, job_id: str) -> JobRecord | None:
        with self._lock:
            return self._jobs.get(job_id)

    def _publish(self, job_id: str, event: dict[str, Any]) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            enriched = {"timestamp": time.time(), **event}
            job.events.append(enriched)
            subs = list(self._subscribers.get(job_id, []))

        for loop, queue in subs:
            try:
                loop.call_soon_threadsafe(queue.put_nowait, enriched)
            except RuntimeError:
                pass

    def start_job(
        self,
        *,
        kind: str,
        target: str,
        worker: Callable[[Callable[[dict[str, Any]], None]], dict[str, Any]],
    ) -> JobRecord:
        job_id = uuid.uuid4().hex[:12]
        record = JobRecord(id=job_id, kind=kind, target=target)
        with self._lock:
            self._jobs[job_id] = record
            self._subscribers[job_id] = []

        def _emit(evt: dict[str, Any]) -> None:
            self._publish(job_id, evt)

        def _runner() -> None:
            try:
                _emit({"stage": "started", "message": f"Iniciando {kind} para '{target}'..."})
                result_payload = worker(_emit)
                with self._lock:
                    record.status = "completed"
                    record.result = result_payload
                    record.finished_at = time.time()
                _emit(
                    {
                        "stage": "done",
                        "message": "Execução concluída.",
                        "result": result_payload,
                    }
                )
            except Exception as err:  # noqa: BLE001
                err_msg = f"{type(err).__name__}: {err}"
                with self._lock:
                    record.status = "failed"
                    record.error = err_msg
                    record.finished_at = time.time()
                _emit(
                    {
                        "stage": "error",
                        "message": err_msg,
                        "error": err_msg,
                    }
                )

        thread = threading.Thread(target=_runner, name=f"forja-job-{job_id}", daemon=True)
        thread.start()
        return record

    def subscribe(self, job_id: str) -> tuple[list[dict[str, Any]], asyncio.Queue]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()
        with self._lock:
            job = self._jobs.get(job_id)
            history = list(job.events) if job else []
            self._subscribers.setdefault(job_id, []).append((loop, queue))
        return history, queue

    def unsubscribe(self, job_id: str, queue: asyncio.Queue) -> None:
        with self._lock:
            subs = self._subscribers.get(job_id, [])
            self._subscribers[job_id] = [item for item in subs if item[1] is not queue]


job_manager = JobManager()
