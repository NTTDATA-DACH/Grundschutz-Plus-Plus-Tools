"""
The one place the pipeline talks to Gemini (google-genai >= 2.34.0, Gemini 4 Hydrogen + Neon).

Two roles, resolved from Settings — never a model name at a call site:
  - `worker` -> GEMINI_MODEL (gemini-4-hydrogen): maker and bulk passes;
  - `judge`  -> GEMINI_JUDGE_MODEL (gemini-4-neon): checker verdicts and relation judgment.
Within a model, cost and quality are dialed per call through `thinking` (low | medium | high |
xhigh) and `max_output_tokens`. There is no silent fallback between the models: an operator
whose project lacks Neon sets GEMINI_JUDGE_MODEL=gemini-4-hydrogen in .env.

Facts the code relies on (verified against the Agent Platform on 3 Dec 2026):
  - temperature/top_p/top_k are ignored, candidate_count and the penalties return 400 — no
    sampling parameters are sent; determinism lives in prompt + schema;
  - there is no explicit caching here. Caching is implicit and PER MODEL: a repeated prompt
    PREFIX (system instruction with rules and corpus) above the minimum (4,096 tokens on the
    Developer API, 6,144 on the Agent Platform) is discounted by 95 %. Hence: nothing volatile
    in the system instruction (no date), the varying item last, one model per phase in one
    go, and `run_pool` warms the prefix with item 0 before fanning out;
  - max_output_tokens counts thinking tokens; above 65,536 the SDK continues in 64K hops
    (`automatic_continuation`), one hop may run 20 minutes — hence the client timeout.

Retries: transient failures (429, 5xx, timeouts, dropped connections) and responses that fail
the JSON schema are retried with exponential backoff, at most `API_MAX_RETRIES` (<= 5) times
per call. Permanent errors (400/401/403/404) raise at once. All google imports are lazy so
importing this module needs no credentials.
"""

import asyncio
import json
import logging
import random
from typing import Any, Awaitable, Callable, Dict, List, Literal, Optional, Sequence, TypeVar

from jsonschema import ValidationError, validate

from constants import PROMPT_CONFIG_PATH

logger = logging.getLogger(__name__)

# One long-decode hop may run 20 minutes before the server closes it (milliseconds).
HTTP_TIMEOUT_MS = 1_200_000
_BACKOFF_MIN_S = 2.0
_BACKOFF_MAX_S = 30.0
# Below this the model thinks the budget away and returns truncated JSON without an error.
MIN_OUTPUT_TOKENS = 32_768
THINKING_LEVELS = ("low", "medium", "high", "xhigh")
# A stable prefix at least this long is expected to hit the implicit cache from call 2 on.
CACHE_PREFIX_MIN_TOKENS = 4_096

Role = Literal["worker", "judge"]

# USD per 1M tokens: uncached input, cached input, output (thinking tokens bill as output).
PRICES_USD_PER_MTOK: Dict[str, Dict[str, float]] = {
    "gemini-4-hydrogen": {"input": 1.50, "cached": 0.075, "output": 7.50},
    "gemini-4-neon": {"input": 3.00, "cached": 0.15, "output": 15.00},
}

_COUNTERS = ("calls", "prompt", "cached", "thoughts", "output", "big_prefix_calls")
# Process-wide ledger per model id: every AiClient instance adds to it, `usage_report()` at
# the end of main.py reads it, so cost surprises show up in the log, not on the invoice.
_LEDGER: Dict[str, Dict[str, int]] = {}


def _blank_counters() -> Dict[str, int]:
    return {k: 0 for k in _COUNTERS}


def reset_usage_ledger() -> None:
    """Clears the process-wide ledger (tests)."""
    _LEDGER.clear()


def cost_usd(model: str, counters: Dict[str, int]) -> Optional[float]:
    """Real cost of the counted tokens; None for a model without a price row."""
    price = PRICES_USD_PER_MTOK.get(model)
    if price is None:
        return None
    uncached = max(0, counters["prompt"] - counters["cached"])
    return (
        uncached * price["input"]
        + counters["cached"] * price["cached"]
        + (counters["output"] + counters["thoughts"]) * price["output"]
    ) / 1_000_000


def usage_report(ledger: Optional[Dict[str, Dict[str, int]]] = None, label: str = "run") -> Dict[str, Dict[str, Any]]:
    """Logs and returns calls, tokens, cache hit rate and USD cost per model.

    A model with more than 3 calls on a cacheable prefix and not one cached token gets an
    explicit WARNING: the prompt order is broken or the prefix is volatile.
    """
    ledger = _LEDGER if ledger is None else ledger
    report: Dict[str, Dict[str, Any]] = {}
    for model in sorted(ledger):
        c = ledger[model]
        hit_rate = (100.0 * c["cached"] / c["prompt"]) if c["prompt"] else 0.0
        usd = cost_usd(model, c)
        report[model] = {
            "calls": c["calls"], "prompt_tokens": c["prompt"], "cached_tokens": c["cached"],
            "thoughts_tokens": c["thoughts"], "output_tokens": c["output"],
            "cache_hit_rate_pct": round(hit_rate, 2),
            "cost_usd": None if usd is None else round(usd, 4),
        }
        cost = "n/a (kein Preis hinterlegt)" if usd is None else f"${usd:,.2f}"
        logger.info(
            f"[{label}] usage {model}: {c['calls']} Calls, input={c['prompt']:,} "
            f"(cached={c['cached']:,}, Hit-Rate {hit_rate:.1f} %), thoughts={c['thoughts']:,}, "
            f"output={c['output']:,}, Kosten {cost}."
        )
        if c["big_prefix_calls"] > 3 and c["cached"] == 0:
            logger.warning(
                f"[{label}] {model}: {c['big_prefix_calls']} Calls mit Prefix >= "
                f"{CACHE_PREFIX_MIN_TOKENS:,} Tokens, aber cached_tokens == 0 — das implizite "
                "Prefix-Caching greift nicht (Prompt-Reihenfolge oder volatiler Prefix?)."
            )
    return report


T = TypeVar("T")
R = TypeVar("R")


async def run_pool(items: Sequence[T], fn: Callable[[T], Awaitable[R]], concurrency: int) -> List[R]:
    """Warm-then-fan-out: runs `fn(items[0])` alone to the end, then the rest with `concurrency` workers.

    The first call writes the implicit prefix cache of its model; a cold fan-out would miss
    the cache on the whole first wave. Results come back in item order. An exception from
    `fn` propagates (the remaining workers are cancelled) — callers that want to survive a
    failed item catch inside `fn`.
    """
    items = list(items)
    if not items:
        return []
    results: List[Any] = [None] * len(items)
    results[0] = await fn(items[0])
    if len(items) == 1:
        return results
    queue: asyncio.Queue = asyncio.Queue()
    for index in range(1, len(items)):
        queue.put_nowait(index)

    async def worker() -> None:
        while True:
            try:
                index = queue.get_nowait()
            except asyncio.QueueEmpty:
                return
            results[index] = await fn(items[index])

    tasks = [asyncio.create_task(worker()) for _ in range(max(1, min(concurrency, len(items) - 1)))]
    try:
        await asyncio.gather(*tasks)
    except BaseException:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise
    return results


def is_recoverable(exc: BaseException) -> bool:
    """True for transient failures only: 429, 5xx, timeouts and connection drops.

    Permanent errors (400 invalid request, 401/403 auth, 404) are not retried — retrying
    wastes quota and hides the real error.
    """
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if isinstance(code, int):
        return code == 429 or 500 <= code < 600
    # Transport-level failures of the HTTP stack (httpx/httpx2 ReadError, httpcore ConnectError, ...; google-genai 3.x moved to httpx2)
    # carry no status and often an empty message; they are connection drops, hence transient.
    if type(exc).__module__.split(".")[0] in ("httpx", "httpcore", "httpx2", "httpcore2"):
        return True
    msg = str(exc).lower()
    return any(s in msg for s in (
        "429", "resource_exhausted", "rate limit", "quota",
        "503", "unavailable", "500", "internal", "502", "504",
        "deadline", "timeout", "timed out", "connection", "reset",
        "name resolution", "nodename nor servname", "network is unreachable", "connecterror",
    ))


def error_detail(exc: BaseException, action: str) -> str:
    """One line with action, code/status and the upstream message — what an operator needs."""
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    status = getattr(exc, "status", None)
    message = getattr(exc, "message", None) or str(exc) or type(exc).__name__
    tag = " ".join(str(p) for p in (code, status) if p)
    prefix = f"{action} failed" + (f" ({tag})" if tag else "")
    return f"{prefix}: {message}" if message else prefix


class OutputTruncatedError(RuntimeError):
    """The model hit MAX_OUTPUT_TOKENS; the output is unusable and a retry cannot fix it."""


class AiClient:
    """Structured-output calls in two roles (worker / judge) with per-call thinking level."""

    def __init__(self, config):
        self.config = config
        config.require_ai_credentials()

        with open(PROMPT_CONFIG_PATH, "r", encoding="utf-8") as f:
            prompt_config = json.load(f)
        base_system_message = prompt_config.get("system_message", "")
        if not base_system_message:
            logger.warning("System message is empty. AI calls will not have a predefined persona.")
        # Purely static: the system instruction is the head of the implicitly cached prefix,
        # so nothing volatile (no date, no run id) may ever be part of it.
        self.system_message = base_system_message

        self.models: Dict[str, str] = {"worker": config.gemini_model, "judge": config.gemini_judge_model}
        self.model = self.models["worker"]
        self._client = None
        # Cumulative token bookkeeping across every successful call of this instance: the
        # total over both models (`usage`) and the split per model id (`usage_by_model`).
        self.usage = {"calls": 0, "prompt": 0, "cached": 0, "thoughts": 0, "output": 0}
        self.usage_by_model: Dict[str, Dict[str, int]] = {}

    def model_for(self, role: str) -> str:
        """Resolves a role to its configured model id; unknown roles are a programming error."""
        try:
            return self.models[role]
        except KeyError:
            raise ValueError(f"unknown role {role!r} — use 'worker' or 'judge'") from None

    def usage_report(self, label: str = "run") -> Dict[str, Dict[str, Any]]:
        """Per-model calls, tokens, cache hit rate and USD cost of this client instance."""
        return usage_report(self.usage_by_model, label)

    # ── client construction (lazy, credentialed) ───────────────────────────────────────────
    def _genai(self):
        if self._client is None:
            from google import genai
            from google.genai import types

            http = types.HttpOptions(timeout=HTTP_TIMEOUT_MS)
            if self.config.gemini_api_key:
                # Gemini Developer API (AI Studio): same SDK surface, no GCP project needed.
                # The key itself is never logged.
                logger.info("Initializing google-genai in Developer-API mode (GEMINI_API_KEY set).")
                self._client = genai.Client(api_key=self.config.gemini_api_key, http_options=http)
            else:
                logger.info(
                    f"Initializing google-genai for project '{self.config.gcp_project_id}' "
                    f"in location '{self.config.region}'."
                )
                kwargs = {"project": self.config.gcp_project_id, "location": self.config.region,
                          "http_options": http}
                # enterprise=True is the Agent Platform flag since google-genai 1.74.0; vertexai=True
                # its legacy alias. Passing both raises — pick one.
                try:
                    self._client = genai.Client(enterprise=True, **kwargs)
                except TypeError:
                    self._client = genai.Client(vertexai=True, **kwargs)
        return self._client

    def log_usage_summary(self, label: str = "run") -> None:
        """Logs the cumulative token totals of this client instance."""
        u = self.usage
        logger.info(
            f"[{label}] Token-Bilanz: {u['calls']} Calls, prompt={u['prompt']:,} "
            f"(davon cached={u['cached']:,}), thoughts={u['thoughts']:,}, output={u['output']:,}."
        )

    # ── config ──────────────────────────────────────────────────────────────────────────────
    def _config(self, json_schema: Dict[str, Any], *, thinking: str, max_output_tokens: int,
                system_instruction: str):
        """GenerateContentConfig without sampling or caching fields (both are void on Gemini 4)."""
        from google.genai import types

        if thinking not in THINKING_LEVELS:
            raise ValueError(f"thinking level {thinking!r} unknown — use one of {THINKING_LEVELS}")
        if max_output_tokens < MIN_OUTPUT_TOKENS:
            raise ValueError(
                f"max_output_tokens={max_output_tokens} is below {MIN_OUTPUT_TOKENS}: the cap "
                "includes thinking tokens, the model would return truncated JSON."
            )

        schema_for_api = json.loads(json.dumps(json_schema))
        schema_for_api.pop("$schema", None)
        return types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_json_schema=schema_for_api,
            thinking_config=types.ThinkingConfig(thinking_level=thinking),
            max_output_tokens=max_output_tokens,
            # Default True on >= 2.30.1; stated explicitly so an older pinned SDK fails loudly here.
            automatic_continuation=True,
        )

    # ── response handling ──────────────────────────────────────────────────────────────────
    def _log_usage(self, response, request_context_log: str, model: Optional[str] = None) -> str:
        """One DEBUG line per call with the numbers that explain cost and truncation.

        Returns the finish reason name. MAX_TOKENS means the output budget was hit (raise
        MAX_OUTPUT_TOKENS); a surviving CONTINUATION means the SDK stopped continuing — both
        are truncation the parser would otherwise report as bad JSON.
        """
        um = getattr(response, "usage_metadata", None)
        cands = getattr(response, "candidates", None) or []
        fr = getattr(cands[0], "finish_reason", None) if cands else None
        fr_name = getattr(fr, "name", None) or (str(fr) if fr else "?")
        prompt = getattr(um, "prompt_token_count", None) or 0
        cached = getattr(um, "cached_content_token_count", None) or 0
        thoughts = getattr(um, "thoughts_token_count", None) or 0
        output = getattr(um, "candidates_token_count", None) or 0
        model = model or self.model
        self.usage["calls"] += 1
        self.usage["prompt"] += prompt
        self.usage["cached"] += cached
        self.usage["thoughts"] += thoughts
        self.usage["output"] += output
        for ledger in (self.usage_by_model, _LEDGER):
            row = ledger.setdefault(model, _blank_counters())
            row["calls"] += 1
            row["prompt"] += prompt
            row["cached"] += cached
            row["thoughts"] += thoughts
            row["output"] += output
            row["big_prefix_calls"] += 1 if prompt >= CACHE_PREFIX_MIN_TOKENS else 0
        logger.debug(
            f"[{request_context_log}] {model}: finish={fr_name} prompt={prompt} "
            f"cached={cached} thoughts={thoughts} out={output}"
        )
        if fr_name not in ("STOP", "?"):
            logger.warning(
                f"[{request_context_log}] {model} ended with finish_reason={fr_name} — "
                "output may be truncated (MAX_TOKENS: raise MAX_OUTPUT_TOKENS)."
            )
        return fr_name

    @staticmethod
    def _response_text(response) -> str:
        """Concatenates the text parts of the first candidate, skipping thought parts."""
        if not getattr(response, "candidates", None):
            raise ValueError("The model response contained no candidates.")
        candidate = response.candidates[0]
        parts = []
        content = getattr(candidate, "content", None)
        for part in (getattr(content, "parts", None) or []):
            if getattr(part, "thought", False):
                continue
            text = getattr(part, "text", None)
            if text:
                parts.append(text)
        raw = "".join(parts).strip()
        if not raw:
            raise ValueError("Model response contained candidates but no extractable text.")
        if raw.startswith("```"):
            raw = raw.strip("`")
            if raw.startswith("json"):
                raw = raw[4:]
        return raw

    # ── the call ────────────────────────────────────────────────────────────────────────────
    async def generate_validated_json_response(
        self,
        prompt: str,
        json_schema: Dict[str, Any],
        request_context_log: str = "Generic AI Request",
        *,
        thinking: Optional[str] = None,
        system_instruction: Optional[str] = None,
        max_output_tokens: Optional[int] = None,
        role: Role = "worker",
    ) -> Any:
        """Generates JSON that validates against `json_schema`.

        `role` picks the model: `worker` (GEMINI_MODEL, default — every call without a role)
        or `judge` (GEMINI_JUDGE_MODEL). `thinking` defaults to MAKER_THINKING_LEVEL for the
        worker and CHECKER_THINKING_LEVEL for the judge. `system_instruction` defaults to the
        shared persona from prompt_config; corpus phases pass their static rules + corpus
        here, so the shared prefix is cached from token 0, and keep `prompt` for the varying
        item.
        """
        model = self.model_for(role)
        thinking = thinking or (
            self.config.checker_thinking_level if role == "judge" else self.config.maker_thinking_level
        )
        max_output_tokens = max_output_tokens or self.config.max_output_tokens
        gen_config = self._config(
            json_schema, thinking=thinking, max_output_tokens=max_output_tokens,
            system_instruction=system_instruction or self.system_message,
        )
        retries = self.config.api_max_retries
        client = self._genai()

        attempt = 0
        while True:
            try:
                logger.debug(
                    f"[{request_context_log}] Attempt {attempt + 1}/{retries + 1}: "
                    f"{model} ({role}) thinking={thinking}"
                )
                response = await client.aio.models.generate_content(
                    model=model, contents=[prompt], config=gen_config,
                )
                fr_name = self._log_usage(response, request_context_log, model)
                raw = self._response_text(response)
                if fr_name == "MAX_TOKENS":
                    # Deterministic: the same prompt overruns the same budget again. Retrying
                    # would re-bill the full prompt plus the whole output budget per attempt.
                    logger.error(f"[{request_context_log}] Output truncated at MAX_OUTPUT_TOKENS="
                                 f"{max_output_tokens}; not retried. Raise MAX_OUTPUT_TOKENS or shrink the batch.")
                    raise OutputTruncatedError(
                        f"finish_reason=MAX_TOKENS at max_output_tokens={max_output_tokens}"
                    )
                try:
                    response_json = json.loads(raw)
                except json.JSONDecodeError as e:
                    logger.error(f"[{request_context_log}] Failed JSON text (first 500 chars): {raw[:500]}")
                    raise ValueError(f"Failed to parse model response as JSON: {str(e).split(':')[0]}") from e
                validate(instance=response_json, schema=json_schema)
                logger.info(f"[{request_context_log}] JSON generated and validated on attempt {attempt + 1}.")
                return response_json
            except OutputTruncatedError:
                raise
            except (ValueError, ValidationError) as e:
                # Bad output (no text, broken JSON, schema violation): ask again, within the cap.
                reason = e.message.split("\n")[0] if isinstance(e, ValidationError) else str(e)
                if attempt >= retries:
                    logger.error(f"[{request_context_log}] Giving up after {attempt + 1} attempts: {reason}")
                    raise
                wait = min(_BACKOFF_MAX_S, _BACKOFF_MIN_S * (2 ** attempt)) * (1 + random.random() * 0.5)
                logger.warning(f"[{request_context_log}] Output unusable ({reason}). Retrying in {wait:.0f}s...")
            except Exception as e:  # noqa: BLE001 — classified below, never swallowed
                if not is_recoverable(e) or attempt >= retries:
                    logger.error(f"[{request_context_log}] {error_detail(e, 'AI call')}", exc_info=True)
                    raise
                wait = min(_BACKOFF_MAX_S, _BACKOFF_MIN_S * (2 ** attempt)) * (1 + random.random() * 0.5)
                logger.warning(f"[{request_context_log}] {error_detail(e, 'AI call')}. Retrying in {wait:.0f}s...")
            attempt += 1
            await asyncio.sleep(wait)
