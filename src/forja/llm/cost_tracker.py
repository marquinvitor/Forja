"""Callback oficial LiteLLM para rastreamento de tokens e custos por execução (sem estado global)."""

from __future__ import annotations

import logging
import threading
from contextlib import contextmanager
from typing import Any, Iterator

from forja.config import DEFAULT_FALLBACK_PRICES_1M
from forja.models import CostSummary, ModelCostBreakdown

logger = logging.getLogger(__name__)


class CostTrackerCallback:
    """Rastreador de tokens e custos isolado por execução e thread-safe.

    Utiliza `litellm.callbacks` com um adaptador `CustomLogger` registrado
    apenas durante o escopo do context manager `track()`, sem monkey-patching
    global de `litellm.completion`.
    """

    def __init__(
        self,
        fallback_prices_1m: dict[str, dict[str, float]] | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._fallback_prices = (
            {k: dict(v) for k, v in fallback_prices_1m.items()}
            if fallback_prices_1m is not None
            else {k: dict(v) for k, v in DEFAULT_FALLBACK_PRICES_1M.items()}
        )
        self._summary = CostSummary()

    def reset(self) -> CostSummary:
        """Zera todos os contadores desta instância e retorna o resumo zerado."""
        with self._lock:
            self._summary = CostSummary()
            return self._summary.model_copy(deep=True)

    def summary(self) -> CostSummary:
        """Retorna cópia imutável do resumo acumulado de tokens e custos."""
        with self._lock:
            return self._summary.model_copy(deep=True)

    def calculate_fallback_cost(
        self,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
    ) -> float:
        """Calcula custo USD pela tabela de fallback quando LiteLLM não conhece o modelo."""
        entry = self._fallback_prices.get(model)
        if not entry:
            clean_model = model.split("/")[-1] if "/" in model else model
            entry = self._fallback_prices.get(clean_model, {"input": 0.15, "output": 0.60})
        price_in = float(entry.get("input", 0.0))
        price_out = float(entry.get("output", 0.0))
        return (prompt_tokens * price_in + completion_tokens * price_out) / 1_000_000.0

    def record_usage(
        self,
        *,
        model_key: str,
        prompt_tokens: int,
        completion_tokens: int,
        total_tokens: int | None = None,
        cost_usd: float | None = None,
    ) -> None:
        """Registra manualmente o uso de uma chamada LLM de forma thread-safe."""
        total = total_tokens if total_tokens is not None else (prompt_tokens + completion_tokens)
        resolved_cost = (
            float(cost_usd)
            if isinstance(cost_usd, (int, float))
            else self.calculate_fallback_cost(model_key, prompt_tokens, completion_tokens)
        )

        with self._lock:
            self._summary.prompt_tokens += prompt_tokens
            self._summary.completion_tokens += completion_tokens
            self._summary.total_tokens += total
            self._summary.cost_usd += resolved_cost
            self._summary.calls += 1

            breakdown = self._summary.by_model.get(model_key)
            if breakdown is None:
                breakdown = ModelCostBreakdown()
                self._summary.by_model[model_key] = breakdown

            breakdown.prompt_tokens += prompt_tokens
            breakdown.completion_tokens += completion_tokens
            breakdown.total_tokens += total
            breakdown.cost_usd += resolved_cost
            breakdown.calls += 1

    def log_success_event(
        self,
        kwargs: dict[str, Any],
        response_obj: Any,
        start_time: Any,
        end_time: Any,
    ) -> None:
        """Processa um evento de sucesso disparado pelo callback do LiteLLM."""
        try:
            usage = getattr(response_obj, "usage", None)
            p_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
            c_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
            t_tokens = int(
                getattr(usage, "total_tokens", p_tokens + c_tokens) or (p_tokens + c_tokens)
            )

            model_req = str(kwargs.get("model") or "")
            model_resp = str(getattr(response_obj, "model", None) or model_req or "desconhecido")

            cost: float | None = kwargs.get("response_cost")
            if cost is None or not isinstance(cost, (int, float)):
                try:
                    import litellm

                    cost = litellm.completion_cost(completion_response=response_obj)
                except Exception:  # noqa: BLE001
                    cost = None

            if cost is None or not isinstance(cost, (int, float)):
                cost = self.calculate_fallback_cost(model_resp, p_tokens, c_tokens)

            model_key = model_req or model_resp
            self.record_usage(
                model_key=model_key,
                prompt_tokens=p_tokens,
                completion_tokens=c_tokens,
                total_tokens=t_tokens,
                cost_usd=cost,
            )
        except Exception as err:  # noqa: BLE001
            logger.warning("Aviso ao rastrear custo/tokens no callback LiteLLM: %s", err)

    @contextmanager
    def track(self) -> Iterator["CostTrackerCallback"]:
        """Registra um CustomLogger oficial em `litellm.callbacks` durante o bloco `with`."""
        import litellm
        from litellm.integrations.custom_logger import CustomLogger

        tracker = self

        class _LiteLLMCallbackAdapter(CustomLogger):
            def log_success_event(self, kwargs, response_obj, start_time, end_time):
                tracker.log_success_event(kwargs, response_obj, start_time, end_time)

            async def async_log_success_event(self, kwargs, response_obj, start_time, end_time):
                tracker.log_success_event(kwargs, response_obj, start_time, end_time)

        adapter = _LiteLLMCallbackAdapter()
        litellm.cache = None
        if not isinstance(litellm.callbacks, list):
            litellm.callbacks = list(litellm.callbacks or [])
        litellm.callbacks.append(adapter)
        try:
            yield self
        finally:
            try:
                litellm.callbacks.remove(adapter)
            except ValueError:
                pass
