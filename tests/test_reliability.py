"""Step 3 reliability, rate-limit, fallback, and failure-handling tests."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.agents.helpdesk_agent import (
    MAX_FALLBACK_ATTEMPTS,
    MAX_PRIMARY_ATTEMPTS,
    MAX_RETRY_WAIT_SECONDS,
    HelpdeskOrchestrator,
    _compute_retry_delay,
    _extract_retry_after_seconds,
)
from app.main import app, get_orchestrator, get_repo, get_retriever
from app.rag.retriever import RetrievalResult


class _FakeRateLimitError(RuntimeError):
    def __init__(self, message: str, retry_after: str | None = None) -> None:
        super().__init__(message)
        self.response = (
            SimpleNamespace(headers={"Retry-After": retry_after})
            if retry_after is not None
            else None
        )


def test_extract_retry_after_header_and_groq_text() -> None:
    exc_hdr = _FakeRateLimitError("429 Too Many Requests", retry_after="4.5")
    assert _extract_retry_after_seconds(exc_hdr) == pytest.approx(4.5)

    exc_sec = RuntimeError("Rate limit reached. Please try again in 13.1025s.")
    assert _extract_retry_after_seconds(exc_sec) == pytest.approx(13.1025)

    exc_ms = RuntimeError("Rate limit reached. Please try again in 850ms.")
    assert _extract_retry_after_seconds(exc_ms) == pytest.approx(0.85)

    assert _extract_retry_after_seconds(RuntimeError("generic error")) is None


def test_compute_retry_delay_is_bounded_with_jitter() -> None:
    delay_hint = _compute_retry_delay(0, retry_after=2.0)
    assert 2.1 <= delay_hint <= 2.5

    delay_capped = _compute_retry_delay(3, retry_after=99.0)
    assert delay_capped == MAX_RETRY_WAIT_SECONDS

    delay_exp = _compute_retry_delay(1, retry_after=None)
    assert 3.1 <= delay_exp <= 3.5


@pytest.mark.asyncio
async def test_fallback_triggers_immediately_when_retry_after_exceeds_cap(fake_repo) -> None:
    class _DummyRet:
        def count_points(self) -> int:
            return 0

        def retrieve(self, query: str) -> RetrievalResult:
            return RetrievalResult(query=query)

    orch = HelpdeskOrchestrator(repo=fake_repo, retriever=_DummyRet())  # type: ignore[arg-type]
    emp = fake_repo.get_employee_profile("E102")
    calls: list[str] = []

    async def fake_attempt(adk_model_name: str, **_kwargs) -> str:
        calls.append(adk_model_name)
        if adk_model_name.endswith("gpt-oss-120b"):
            raise _FakeRateLimitError(
                "RateLimitError: 429 TPM Limit 8000. Please try again in 13.1025s."
            )
        return "Fallback model answered your leave policy question."

    sleep_mock = AsyncMock()
    with (
        patch.object(orch, "_run_single_attempt", side_effect=fake_attempt),
        patch("app.agents.helpdesk_agent.asyncio.sleep", new=sleep_mock),
    ):
        res = await orch.handle_turn("What is the leave policy?", emp)

    assert res.status == "ok"
    assert res.model_used == "groq/openai/gpt-oss-20b"
    assert calls == ["groq/openai/gpt-oss-120b", "groq/openai/gpt-oss-20b"]
    # Wait > cap with fallback available must skip sleeping on primary
    sleep_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_rate_limit_exhausted_stops_bounded_and_returns_friendly_msg(fake_repo) -> None:
    class _DummyRet:
        def retrieve(self, query: str) -> RetrievalResult:
            return RetrievalResult(query=query)

    orch = HelpdeskOrchestrator(repo=fake_repo, retriever=_DummyRet())  # type: ignore[arg-type]
    emp = fake_repo.get_employee_profile("E102")
    calls: list[str] = []

    async def always_429(adk_model_name: str, **_kwargs) -> str:
        calls.append(adk_model_name)
        raise _FakeRateLimitError("429 rate limit exceeded. Please try again in 1.0s.")

    sleep_mock = AsyncMock()
    with (
        patch.object(orch, "_run_single_attempt", side_effect=always_429),
        patch("app.agents.helpdesk_agent.asyncio.sleep", new=sleep_mock),
    ):
        res = await orch.handle_turn("What is the leave policy?", emp)

    assert res.status == "error"
    assert res.blocked_reason == "rate_limited"
    assert "temporarily rate-limited" in res.answer.lower()
    assert len(calls) == MAX_PRIMARY_ATTEMPTS + MAX_FALLBACK_ATTEMPTS
    assert sleep_mock.await_count == 2  # Once after primary #1, once after fallback #1


@pytest.mark.asyncio
async def test_groq_unavailable_and_timeout_return_safe_messages(fake_repo) -> None:
    class _DummyRet:
        def retrieve(self, query: str) -> RetrievalResult:
            return RetrievalResult(query=query)

    orch = HelpdeskOrchestrator(repo=fake_repo, retriever=_DummyRet())  # type: ignore[arg-type]
    emp = fake_repo.get_employee_profile("E102")

    async def fail_503(**_kwargs) -> str:
        raise RuntimeError("ServiceUnavailableError: 503 service unavailable")

    with patch.object(orch, "_run_single_attempt", side_effect=fail_503):
        res_503 = await orch.handle_turn("What is the leave policy?", emp)
    assert res_503.status == "error"
    assert res_503.blocked_reason == "service_unavailable"
    assert "currently unavailable" in res_503.answer.lower()

    async def fail_timeout(**_kwargs) -> str:
        raise TimeoutError("Request timed out after 30s")

    with patch.object(orch, "_run_single_attempt", side_effect=fail_timeout):
        res_to = await orch.handle_turn("What is the leave policy?", emp)
    assert res_to.status == "error"
    assert res_to.blocked_reason == "timeout"
    assert "timed out" in res_to.answer.lower()


@pytest.mark.asyncio
async def test_shared_session_service_across_primary_and_fallback(fake_repo) -> None:
    class _DummyRet:
        def retrieve(self, query: str) -> RetrievalResult:
            return RetrievalResult(query=query)

    orch = HelpdeskOrchestrator(repo=fake_repo, retriever=_DummyRet())  # type: ignore[arg-type]
    _, s_primary = orch._get_runner("groq/openai/gpt-oss-120b")
    _, s_fallback = orch._get_runner("groq/openai/gpt-oss-20b")
    assert s_primary is s_fallback


def test_postgres_and_qdrant_unavailable_health_and_auth() -> None:
    class _DownRepo:
        def ping(self) -> bool:
            return False

        def list_public_demo_accounts(self):
            raise ConnectionError("postgres offline")

        def get_employee_auth_record(self, _employee_id: str):
            raise ConnectionError("postgres offline")

        def get_active_session_employee(self, _token_hash: str):
            return None

    class _DownRetriever:
        def count_points(self) -> int:
            raise ConnectionError("qdrant offline")

    app.dependency_overrides[get_repo] = lambda: _DownRepo()
    app.dependency_overrides[get_retriever] = lambda: _DownRetriever()
    app.dependency_overrides[get_orchestrator] = lambda: None
    try:
        with TestClient(app) as tc:
            h = tc.get("/health")
            assert h.status_code == 200
            data = h.json()
            assert data["status"] == "degraded"
            assert data["postgres"] == "unavailable"
            assert data["qdrant"] == "unavailable"

            da = tc.get("/auth/demo-accounts")
            assert da.status_code == 503
            assert "postgres offline" not in da.text.lower()

            lg = tc.post("/auth/login", json={"employee_id": "E102", "passcode": "x"})
            assert lg.status_code == 503
            assert "postgres offline" not in lg.text.lower()
    finally:
        app.dependency_overrides.clear()


def test_invalid_and_empty_chat_inputs(fake_repo) -> None:
    class _DummyRet:
        def count_points(self) -> int:
            return 0

        def retrieve(self, query: str) -> RetrievalResult:
            return RetrievalResult(query=query)

    orch = HelpdeskOrchestrator(repo=fake_repo, retriever=_DummyRet())  # type: ignore[arg-type]
    app.dependency_overrides[get_repo] = lambda: fake_repo
    app.dependency_overrides[get_retriever] = lambda: _DummyRet()
    app.dependency_overrides[get_orchestrator] = lambda: orch
    try:
        with TestClient(app) as tc:
            assert tc.post("/auth/login", json={"employee_id": "E102", "passcode": "demo-e102"}).status_code == 200
            # Whitespace-only blocked cleanly by input_guard
            r_ws = tc.post("/chat", json={"message": "   "})
            assert r_ws.status_code == 200
            assert r_ws.json()["status"] == "blocked"
            assert r_ws.json()["blocked_reason"] == "empty_input"
            # Empty string rejected by Pydantic validation (422)
            r_empty = tc.post("/chat", json={"message": ""})
            assert r_empty.status_code == 422
    finally:
        app.dependency_overrides.clear()
