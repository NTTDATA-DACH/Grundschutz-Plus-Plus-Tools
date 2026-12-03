"""Offline tests of the Gemini 4 two-role client: roles, thinking level, output floor, static
system instruction, warm-then-fan-out pool, usage report with cost and cache hit rate."""

import asyncio
import datetime
import logging
from types import SimpleNamespace

import pytest

from clients import ai_client as mod
from config import Settings

SCHEMA = {"type": "object", "properties": {"a": {"type": "integer"}}, "required": ["a"]}
SAMPLING = ("temperature", "top_p", "top_k", "candidate_count", "frequency_penalty", "presence_penalty", "seed")


def _settings(**over):
    base = {"TEST": "true", "API_MAX_RETRIES": "0"}
    base.update(over)
    return Settings(_env_file=None, **base)


def _response(prompt=10, cached=0, thoughts=0, output=0):
    part = SimpleNamespace(text='{"a": 1}', thought=False)
    cand = SimpleNamespace(finish_reason=SimpleNamespace(name="STOP"), content=SimpleNamespace(parts=[part]))
    usage = SimpleNamespace(prompt_token_count=prompt, cached_content_token_count=cached,
                            thoughts_token_count=thoughts, candidates_token_count=output)
    return SimpleNamespace(candidates=[cand], usage_metadata=usage)


class FakeGenai:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        outer = self

        async def generate_content(*, model, contents, config):
            outer.calls.append({"model": model, "contents": contents, "config": config})
            return outer.responses.pop(0)

        self.aio = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))


@pytest.fixture(autouse=True)
def _clean_ledger():
    mod.reset_usage_ledger()
    yield
    mod.reset_usage_ledger()


def _client(monkeypatch, responses, **over):
    client = mod.AiClient(_settings(**over))
    fake = FakeGenai(responses)
    monkeypatch.setattr(client, "_genai", lambda: fake)
    return client, fake


def test_defaults_are_hydrogen_worker_and_neon_judge():
    cfg = _settings()
    assert cfg.gemini_model == "gemini-4-hydrogen"
    assert cfg.gemini_judge_model == "gemini-4-neon"
    assert (cfg.maker_thinking_level, cfg.checker_thinking_level) == ("medium", "high")
    assert cfg.max_output_tokens == 65_536


async def test_roles_resolve_to_models_and_default_is_worker(monkeypatch):
    client, fake = _client(monkeypatch, [_response(), _response(), _response()])
    await client.generate_validated_json_response("p", SCHEMA, "t")
    await client.generate_validated_json_response("p", SCHEMA, "t", role="worker")
    await client.generate_validated_json_response("p", SCHEMA, "t", role="judge")
    assert [c["model"] for c in fake.calls] == ["gemini-4-hydrogen", "gemini-4-hydrogen", "gemini-4-neon"]
    with pytest.raises(ValueError, match="unknown role"):
        await client.generate_validated_json_response("p", SCHEMA, "t", role="checker")


async def test_judge_model_is_an_operator_setting_not_a_code_fallback(monkeypatch):
    client, fake = _client(monkeypatch, [_response()], GEMINI_JUDGE_MODEL="gemini-4-hydrogen",
                           CHECKER_THINKING_LEVEL="xhigh")
    await client.generate_validated_json_response("p", SCHEMA, "t", role="judge")
    assert fake.calls[0]["model"] == "gemini-4-hydrogen"
    level = fake.calls[0]["config"].thinking_config.thinking_level
    assert str(getattr(level, "value", level)).lower() == "xhigh"


async def test_every_call_sets_thinking_level_and_no_sampling(monkeypatch):
    client, fake = _client(monkeypatch, [_response(), _response()])
    await client.generate_validated_json_response("p", SCHEMA, "t")
    await client.generate_validated_json_response("p", SCHEMA, "t", role="judge")
    levels = []
    for call in fake.calls:
        cfg = call["config"]
        level = cfg.thinking_config.thinking_level
        levels.append(str(getattr(level, "value", level)).lower())
        for name in SAMPLING:
            assert getattr(cfg, name, None) is None, name
        assert cfg.max_output_tokens == 65_536
    assert levels == ["medium", "high"]  # worker -> MAKER_THINKING_LEVEL, judge -> CHECKER_THINKING_LEVEL


async def test_output_budget_below_floor_is_a_hard_error(monkeypatch):
    client, fake = _client(monkeypatch, [_response()])
    with pytest.raises(ValueError, match="32768"):
        await client.generate_validated_json_response("p", SCHEMA, "t", max_output_tokens=mod.MIN_OUTPUT_TOKENS - 1)
    assert fake.calls == []
    with pytest.raises(ValueError):
        _settings(MAX_OUTPUT_TOKENS="8192")
    with pytest.raises(ValueError):
        _settings(CHECKER_THINKING_LEVEL="ultra")


async def test_system_instruction_is_static_and_per_phase_override_is_sent(monkeypatch):
    client, fake = _client(monkeypatch, [_response(), _response()])
    today = datetime.date.today()
    assert "Today's date" not in client.system_message
    assert today.isoformat() not in client.system_message
    assert mod.AiClient(_settings()).system_message == client.system_message
    await client.generate_validated_json_response("item", SCHEMA, "t")
    await client.generate_validated_json_response("item", SCHEMA, "t", system_instruction="REGELN\nKORPUS")
    assert fake.calls[0]["config"].system_instruction == client.system_message
    assert fake.calls[1]["config"].system_instruction == "REGELN\nKORPUS"
    assert fake.calls[1]["contents"] == ["item"]


async def test_run_pool_warms_with_item_zero_before_fan_out():
    events = []
    running = 0
    peak = 0

    async def fn(i):
        nonlocal running, peak
        events.append(("start", i))
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0.01 if i else 0.03)
        running -= 1
        events.append(("end", i))
        return i * 10

    out = await mod.run_pool(list(range(9)), fn, concurrency=3)
    assert out == [i * 10 for i in range(9)]
    assert events[0] == ("start", 0) and events[1] == ("end", 0)  # nothing starts before 0 ends
    assert peak == 3
    assert await mod.run_pool([], fn, 3) == []
    assert await mod.run_pool([7], fn, 3) == [70]


async def test_run_pool_propagates_errors():
    async def fn(i):
        if i == 2:
            raise RuntimeError("boom")
        return i

    with pytest.raises(RuntimeError, match="boom"):
        await mod.run_pool([0, 1, 2, 3], fn, 2)


async def test_usage_report_costs_and_hit_rate_per_model(monkeypatch, caplog):
    client, _ = _client(monkeypatch, [
        _response(prompt=1_000_000, cached=0, thoughts=100_000, output=100_000),
        _response(prompt=1_000_000, cached=800_000, thoughts=0, output=0),
        _response(prompt=1_000_000, cached=500_000, thoughts=50_000, output=50_000),
    ])
    await client.generate_validated_json_response("p", SCHEMA, "t")
    await client.generate_validated_json_response("p", SCHEMA, "t")
    await client.generate_validated_json_response("p", SCHEMA, "t", role="judge")
    with caplog.at_level(logging.INFO, logger=mod.logger.name):
        report = client.usage_report("test")
    hydrogen, neon = report["gemini-4-hydrogen"], report["gemini-4-neon"]
    assert hydrogen["calls"] == 2 and neon["calls"] == 1
    assert hydrogen["cache_hit_rate_pct"] == 40.0
    # 1.2M uncached * 1.50 + 0.8M cached * 0.075 + 0.2M out * 7.50
    assert hydrogen["cost_usd"] == pytest.approx(1.8 + 0.06 + 1.5)
    # 0.5M * 3.00 + 0.5M * 0.15 + 0.1M * 15.00
    assert neon["cost_usd"] == pytest.approx(1.5 + 0.075 + 1.5)
    assert mod.usage_report(label="global") == report  # process-wide ledger sees the same calls
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


async def test_usage_report_warns_when_a_cacheable_prefix_never_hits(monkeypatch, caplog):
    client, _ = _client(monkeypatch, [_response(prompt=5_000) for _ in range(4)])
    for _ in range(4):
        await client.generate_validated_json_response("p", SCHEMA, "t")
    with caplog.at_level(logging.WARNING, logger=mod.logger.name):
        client.usage_report("test")
    assert any("cached_tokens == 0" in r.getMessage() for r in caplog.records)


def test_unknown_model_has_no_invented_price():
    assert mod.cost_usd("some-other-model", mod._blank_counters()) is None
