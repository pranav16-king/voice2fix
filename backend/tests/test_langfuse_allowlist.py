"""Tests ensuring Langfuse exports ONLY allowlisted 6-agent spans with compact, redacted payloads."""

from __future__ import annotations

from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.core import llm as llm_mod
from app.core import tracing


class _RecordingObservation:
    def __init__(self, kwargs: dict) -> None:
        self.kwargs = kwargs
        self.updates: list[dict] = []

    def update(self, **kwargs) -> None:
        self.updates.append(kwargs)


class _FakeLangfuseClient:
    def __init__(self) -> None:
        self.observations: list[_RecordingObservation] = []
        self.propagated: list[dict] = []

    @contextmanager
    def start_as_current_observation(self, **kwargs):
        obs = _RecordingObservation(kwargs)
        self.observations.append(obs)
        yield obs

    def create_trace_id(self, seed: str | None = None) -> str:
        return "a" * 32

    def auth_check(self) -> bool:
        return True

    def flush(self) -> None:
        return None


def _configure_fake_client(fake: _FakeLangfuseClient):
    settings = SimpleNamespace(
        langfuse_configured=True,
        langfuse_base_url="https://us.cloud.langfuse.com",
        publish_demo_traces=False,
        export_sdk_env=lambda: None,
    )

    @contextmanager
    def _fake_propagate(**kwargs):
        fake.propagated.append(kwargs)
        yield

    return (
        patch.object(tracing, "get_settings", return_value=settings),
        patch.object(tracing, "get_langfuse_client", return_value=fake),
        patch("langfuse.propagate_attributes", side_effect=_fake_propagate),
    )


def test_unallowlisted_spans_never_sent_to_langfuse() -> None:
    fake = _FakeLangfuseClient()
    p1, p2, p3 = _configure_fake_client(fake)
    with p1, p2, p3:
        for noisy in (
            "predictive_run_scan",
            "predictive_bottleneck_insights",
            "rag_verify_index",
            "rag_index_ticket",
            "rag_index_attachment",
            "intake_polish_text",
            "intake_patch_draft",
            "intake_create_manual_draft",
            "llm_generate_json",
            "llm_analyze_image",
        ):
            with tracing.trace_span(noisy, as_type="agent", input_data={"x": 1}) as span:
                span.update(output={"ignored": True})
    assert fake.observations == []
    assert fake.propagated == []


def test_observe_agent_decorator_is_noop() -> None:
    @tracing.observe_agent(name="predictive_run_scan", as_type="agent")
    def sample_fn(x: int) -> int:
        return x + 1

    assert sample_fn.__name__ == "sample_fn"
    assert sample_fn(41) == 42


def test_emit_false_suppresses_allowlisted_span() -> None:
    fake = _FakeLangfuseClient()
    p1, p2, p3 = _configure_fake_client(fake)
    with p1, p2, p3:
        with tracing.trace_span(
            "agent_5.predictive_sla",
            as_type="evaluator",
            input_data={"ticket_id": "GRV-1"},
            emit=False,
        ) as span:
            span.update(output={"band": "LOW"})
    assert fake.observations == []


def test_allowlisted_spans_redact_pii_and_compact_payloads() -> None:
    fake = _FakeLangfuseClient()
    p1, p2, p3 = _configure_fake_client(fake)
    long_text = "x" * 600
    with p1, p2, p3:
        for name in sorted(tracing.ALLOWED_LANGFUSE_OBSERVATIONS):
            with tracing.trace_span(
                name,
                as_type="agent",
                trace_id="b" * 32,
                session_id="SES-1",
                user_id="USR-REAL-CITIZEN-123",
                tags=["agent:test"],
                input_data={
                    "ticket_id": "GRV-20261230-0001",
                    "email": "citizen@example.com",
                    "mobile": "9876543210",
                    "phone": "+919876543210",
                    "raw_text": "secret complaint",
                    "transcript": "secret transcript",
                    "description_scrubbed": "should redact",
                    "system_prompt": "internal prompt",
                    "prompt": "raw llm prompt",
                    "lat": 19.15,
                    "lng": 77.31,
                    "api_key": "sk-secret-123",
                    "empty_val": "",
                    "none_val": None,
                    "empty_list": [],
                },
                metadata={"note": long_text, "empty_dict": {}},
            ) as span:
                span.update(
                    output={
                        "decision": "AUTO_ROUTE",
                        "description": "must be redacted",
                        "items": list(range(30)),
                        "empty_out": None,
                    }
                )

    assert len(fake.observations) == len(tracing.ALLOWED_LANGFUSE_OBSERVATIONS)
    first_obs = fake.observations[0]
    inp = first_obs.kwargs["input"]
    for secret_key in (
        "email",
        "mobile",
        "phone",
        "raw_text",
        "transcript",
        "description_scrubbed",
        "system_prompt",
        "prompt",
        "lat",
        "lng",
        "api_key",
    ):
        assert inp[secret_key] == "[REDACTED_PII]", secret_key
    assert "empty_val" not in inp
    assert "none_val" not in inp
    assert "empty_list" not in inp

    assert len(first_obs.kwargs["metadata"]["note"]) == 403  # 400 + "..."
    assert "empty_dict" not in first_obs.kwargs["metadata"]

    upd = first_obs.updates[0]["output"]
    assert upd["decision"] == "AUTO_ROUTE"
    assert upd["description"] == "[REDACTED_PII]"
    assert len(upd["items"]) == 15
    assert "empty_out" not in upd

    # propagate_attributes carries only session_id, hashed user_id, tags (no duplicate metadata)
    prop = fake.propagated[0]
    assert set(prop.keys()) == {"session_id", "user_id", "tags"}
    assert prop["user_id"].startswith("uid_")
    assert "USR-REAL-CITIZEN-123" not in prop["user_id"]


def test_openinference_auto_instrumentation_disabled() -> None:
    llm_mod._otel_instrumented = False
    llm_mod._otel_starting = False
    with patch("threading.Thread") as mock_thread:
        llm_mod._ensure_openinference()
        mock_thread.assert_not_called()
    llm_mod._run_openinference_init()
    assert llm_mod._otel_instrumented is True
    assert llm_mod._otel_starting is False
