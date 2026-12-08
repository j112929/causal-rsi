import json
import os
from time import perf_counter, sleep
from typing import Any

import httpx

from causal_eval.pilot.config import PilotConfig, digest
from causal_eval.pilot.ledger import AmbiguousCall, Ledger
from causal_eval.pilot.tokenizer import encoding


class ModelFailure(RuntimeError):
    pass


class OfflineModel:
    """Deterministic format/restore fixture, never consumes gold answers."""

    real = False
    name = "offline-fixture-not-a-real-model"

    def complete(
        self, messages: list[dict], stage: str, seed: int, job_id: str, ledger: Ledger
    ) -> str:
        started = perf_counter()
        if stage == "plan":
            result = {
                "plan": "Find related evidence then connect it",
                "query": messages[1]["content"],
            }
        elif stage == "read":
            result = {"notes": "Offline fixture read", "query": messages[1]["content"]}
        else:
            result = {"answer": "offline-unknown"}
        raw = json.dumps(result)
        ledger.event(
            job_id,
            "model",
            stage=stage,
            real=False,
            model=self.name,
            messages=messages,
            response=raw,
            seed=seed,
            duration_seconds=perf_counter() - started,
            usd=0,
            usage={"input_tokens": None, "output_tokens": None, "cached_tokens": None},
        )
        return raw


class OpenAIModel:
    real = True

    def __init__(self, config: PilotConfig, approved: bool, transport: Any = None):
        if not approved:
            raise PermissionError("Paid API calls require explicit approval")
        self.config, self.name = config, config.model
        self.encoding = encoding()
        self.client = httpx.Client(timeout=config.timeout_seconds, transport=transport)

    def complete(
        self, messages: list[dict], stage: str, seed: int, job_id: str, ledger: Ledger
    ) -> str:
        cfg = self.config
        key = os.environ.get("OPENAI_API_KEY")
        if not key:
            raise ModelFailure("OPENAI_API_KEY is not set")
        # Includes a conservative framing allowance; actual provider usage is authoritative.
        local_tokens = (
            sum(
                len(self.encoding.encode(m["content"], disallowed_special=())) + 16
                for m in messages
            )
            + 32
        )
        if local_tokens > cfg.max_input_tokens:
            raise ModelFailure("Input exceeds prospectively specified token limit")
        body = {
            "model": cfg.model,
            "messages": messages,
            "temperature": cfg.temperature,
            "max_tokens": cfg.output_limits[stage],
            "response_format": {"type": "json_object"},
            "seed": seed,
        }
        cache_key = getattr(cfg, "prompt_cache_key", None)
        if cache_key:
            body["prompt_cache_key"] = cache_key
        prices = cfg.prices_per_million
        reserve = (
            (cfg.max_input_tokens + 512) * prices["input"]
            + cfg.output_limits[stage] * prices["output"]
        ) / 1e6
        for attempt in range(cfg.max_attempts):
            call_id = digest({"job": job_id, "stage": stage, "body": body, "attempt": attempt})
            prior = ledger.call(call_id)
            if prior:
                if prior["status"] == "complete":
                    return str(prior["raw_answer"])
                if prior["status"] == "http_error" and prior.get("retryable"):
                    continue
                raise AmbiguousCall("Prior unknown/nonretryable call is not automatically reissued")
            payload = {
                "stage": stage,
                "attempt": attempt + 1,
                "model": cfg.model,
                "request_hash": digest(body),
                "messages": messages,
                "seed": seed,
                "price_source": cfg.price_source,
                "prices": prices,
                "billing": "estimate, not invoice",
                "local_input_tokens": local_tokens,
            }
            if cache_key:
                payload["prompt_cache_key"] = cache_key
                payload["cache_policy"] = "routing namespace only; cache not claimed disabled"
            ledger.reserve(call_id, job_id, reserve, payload)
            begin = perf_counter()
            try:
                response = self.client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": "Bearer " + key},
                    json=body,
                )
            except httpx.RequestError as exc:
                payload.update(
                    error=type(exc).__name__,
                    duration_seconds=perf_counter() - begin,
                    usage=None,
                    billing="unknown; conservative reservation retained",
                )
                ledger.finish_call(call_id, "unknown", reserve, payload)
                ledger.event(job_id, "model_failure", call_id=call_id, **payload)
                # Timeout may have reached the provider; never silently duplicate it.
                raise ModelFailure(
                    "Transport failure; possible charge retained, no automatic retry"
                ) from None
            payload.update(
                duration_seconds=perf_counter() - begin,
                http_status=response.status_code,
                request_id=response.headers.get("x-request-id"),
            )
            if response.status_code != 200:
                retryable = response.status_code in {429, 500, 502, 503, 504}
                payload.update(
                    usage=None,
                    error="provider_http_error",
                    retryable=retryable,
                    billing="unknown; reservation retained",
                )
                ledger.finish_call(call_id, "http_error", reserve, payload)
                ledger.event(job_id, "model_failure", call_id=call_id, **payload)
                if retryable and attempt + 1 < cfg.max_attempts:
                    sleep(cfg.retry_delay_seconds)
                    continue
                raise ModelFailure(
                    f"Provider HTTP {response.status_code}; response body not logged"
                )
            try:
                data = response.json()
                usage = data.get("usage")
                raw = data["choices"][0]["message"]["content"]
                if not isinstance(raw, str) or data.get("model") != cfg.model:
                    raise ValueError("Unexpected response/model")
                if not usage or "prompt_tokens" not in usage or "completion_tokens" not in usage:
                    raise ValueError("Missing actual usage")
                input_tokens, output_tokens = usage["prompt_tokens"], usage["completion_tokens"]
                cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
                if not (
                    isinstance(input_tokens, int)
                    and isinstance(output_tokens, int)
                    and isinstance(cached, int)
                    and input_tokens >= 0
                    and output_tokens >= 0
                    and 0 <= cached <= input_tokens
                ):
                    raise ValueError("Invalid provider usage")
                cost = (
                    (input_tokens - cached) * prices["input"]
                    + cached * prices["cached_input"]
                    + output_tokens * prices["output"]
                ) / 1e6
                payload.update(
                    raw_answer=raw,
                    usage={
                        "input_tokens": input_tokens,
                        "output_tokens": output_tokens,
                        "cached_tokens": cached,
                    },
                    provider_usage=usage,
                    response_model=data["model"],
                    system_fingerprint=data.get("system_fingerprint"),
                    finish_reason=data["choices"][0].get("finish_reason"),
                )
            except (KeyError, ValueError, TypeError):
                payload.update(
                    error="invalid_or_unmetered_response",
                    usage=None,
                    billing="unknown; conservative reservation retained",
                )
                ledger.finish_call(call_id, "unknown", reserve, payload)
                raise ModelFailure(
                    "Invalid response or missing usage; reservation retained"
                ) from None
            ledger.finish_call(call_id, "complete", cost, payload)
            ledger.event(job_id, "model", call_id=call_id, **payload)
            return raw
        raise ModelFailure("Retry attempts exhausted")
