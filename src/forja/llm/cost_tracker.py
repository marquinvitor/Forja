"""Callback oficial LiteLLM para rastreamento de tokens e custos por execução (sem estado global)."""

from __future__ import annotations

import logging
import threading
from contextlib import contextmanager
from typing import Any, Iterator, Sequence

from forja.config import DEFAULT_FALLBACK_PRICES_1M
from forja.models import CostSummary, ModelCostBreakdown

logger = logging.getLogger(__name__)


def _extract_usage_counts(response_obj: Any) -> tuple[int, int, int]:
    """Extrai (prompt_tokens, completion_tokens, total_tokens) de respostas LiteLLM ou dicts."""
    usage = None
    if isinstance(response_obj, dict):
        usage = response_obj.get("usage")
    else:
        usage = getattr(response_obj, "usage", None)
        if usage is None:
            extra = getattr(response_obj, "model_extra", None)
            if isinstance(extra, dict):
                usage = extra.get("usage")

    if usage is None:
        return 0, 0, 0

    def _get_int(obj: Any, *keys: str) -> int:
        for key in keys:
            val = obj.get(key) if isinstance(obj, dict) else getattr(obj, key, None)
            if val is not None:
                try:
                    return int(val)
                except (TypeError, ValueError):
                    pass
        return 0

    prompt_tokens = _get_int(usage, "prompt_tokens", "input_tokens")
    completion_tokens = _get_int(usage, "completion_tokens", "output_tokens")
    total_tokens = _get_int(usage, "total_tokens") or (prompt_tokens + completion_tokens)
    return prompt_tokens, completion_tokens, total_tokens


class CostTrackerCallback:
    """Rastreador de tokens e custos isolado por execução e thread-safe.

    Registra um adaptador `CustomLogger` em `litellm.success_callback` (e
    `_async_success_callback`), evitando que `crewai.LLM.set_callbacks()` —
    que sobrescreve `litellm.callbacks` — descarte o rastreador durante a
    execução dos agentes.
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
        calls: int = 1,
    ) -> None:
        """Registra o uso de uma ou mais chamadas LLM de forma thread-safe."""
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
            self._summary.calls += calls

            breakdown = self._summary.by_model.get(model_key)
            if breakdown is None:
                breakdown = ModelCostBreakdown()
                self._summary.by_model[model_key] = breakdown

            breakdown.prompt_tokens += prompt_tokens
            breakdown.completion_tokens += completion_tokens
            breakdown.total_tokens += total
            breakdown.cost_usd += resolved_cost
            breakdown.calls += calls

    def log_success_event(
        self,
        kwargs: dict[str, Any],
        response_obj: Any,
        start_time: Any,
        end_time: Any,
    ) -> None:
        """Processa um evento de sucesso disparado pelo callback do LiteLLM."""
        try:
            p_tokens, c_tokens, t_tokens = _extract_usage_counts(response_obj)
            if p_tokens == 0 and c_tokens == 0 and t_tokens == 0:
                return

            model_req = str(kwargs.get("model") or "")
            resp_model = (
                response_obj.get("model")
                if isinstance(response_obj, dict)
                else getattr(response_obj, "model", None)
            )
            model_resp = str(resp_model or model_req or "desconhecido")

            cost: float | None = kwargs.get("response_cost")
            if cost is None or not isinstance(cost, (int, float)) or cost <= 0:
                try:
                    import litellm

                    computed = litellm.completion_cost(completion_response=response_obj)
                    cost = float(computed) if computed and computed > 0 else None
                except Exception:  # noqa: BLE001
                    cost = None

            if cost is None or not isinstance(cost, (int, float)) or cost <= 0:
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

    def sync_from_llms(self, llms: Sequence[Any]) -> None:
        """Rede de segurança: se o callback LiteLLM não capturou eventos (ex.: provedor nativo),
        coleta os contadores internos de cada instância `crewai.LLM`."""
        with self._lock:
            already_tracked = self._summary.total_tokens > 0
        if already_tracked:
            return

        seen_ids: set[int] = set()
        for llm in llms:
            if llm is None or id(llm) in seen_ids:
                continue
            seen_ids.add(id(llm))
            getter = getattr(llm, "get_token_usage_summary", None)
            if not callable(getter):
                continue
            try:
                metrics = getter()
                p_tokens = int(getattr(metrics, "prompt_tokens", 0) or 0)
                c_tokens = int(getattr(metrics, "completion_tokens", 0) or 0)
                t_tokens = int(getattr(metrics, "total_tokens", 0) or (p_tokens + c_tokens))
                reqs = int(getattr(metrics, "successful_requests", 0) or 0)
                if t_tokens <= 0 and p_tokens <= 0 and c_tokens <= 0:
                    continue
                model_name = str(getattr(llm, "model", "desconhecido"))
                self.record_usage(
                    model_key=model_name,
                    prompt_tokens=p_tokens,
                    completion_tokens=c_tokens,
                    total_tokens=t_tokens,
                    cost_usd=None,
                    calls=max(reqs, 1),
                )
            except Exception as err:  # noqa: BLE001
                logger.warning("Aviso ao sincronizar tokens do LLM CrewAI: %s", err)

    @contextmanager
    def track(self) -> Iterator["CostTrackerCallback"]:
        """Registra o CustomLogger em `litellm.success_callback` e `_async_success_callback`."""
        import litellm
        from litellm.integrations.custom_logger import CustomLogger

        tracker = self

        class _ForjaCostLogger(CustomLogger):
            def log_success_event(self, kwargs, response_obj, start_time, end_time):
                tracker.log_success_event(kwargs, response_obj, start_time, end_time)

            async def async_log_success_event(self, kwargs, response_obj, start_time, end_time):
                tracker.log_success_event(kwargs, response_obj, start_time, end_time)

        adapter = _ForjaCostLogger()
        litellm.cache = None

        if not isinstance(litellm.success_callback, list):
            litellm.success_callback = list(litellm.success_callback or [])
        litellm.success_callback.append(adapter)

        async_list = getattr(litellm, "_async_success_callback", None)
        if isinstance(async_list, list):
            async_list.append(adapter)

        try:
            yield self
        finally:
            try:
                litellm.success_callback.remove(adapter)
            except ValueError:
                pass
            if isinstance(async_list, list):
                try:
                    async_list.remove(adapter)
                except ValueError:
                    pass
