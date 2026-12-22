"""Regression tests for all five Step 5 defects."""

from unittest.mock import AsyncMock, patch

import pytest

from app.agents.helpdesk_agent import HelpdeskOrchestrator, _current_turn
from app.guardrails.input_guard import check_input
from app.guardrails.output_guard import extract_urls, filter_output
from app.guardrails.pii_redaction import redact_pii
from app.rag.retriever import RetrievalResult, RetrievedChunk


def test_defect1_password_prose_with_newline_preserved_while_secrets_redacted() -> None:
    prose = (
        "Here is how to reset a locked corporate password:\n\n"
        "1. Open the Northstar Identity Portal.\n"
        "2. Select Forgot Password."
    )
    assert redact_pii(prose) == prose
    assert "1. Open the Northstar Identity Portal." in redact_pii(prose)

    # Actual same-line secrets MUST still be redacted
    assert "MyRealSecret99" not in redact_pii("password=MyRealSecret99")
    assert "MyRealSecret99" not in redact_pii("password: MyRealSecret99")
    assert "123456" not in redact_pii("passcode=123456")
    assert "gsk_1234567890abcdefghijklmnop" not in redact_pii("api_key: gsk_1234567890abcdefghijklmnop")


def test_defect2_unverified_urls_stripped_while_grounded_urls_preserved() -> None:
    retrieved_text = "Open https://identity.northstar-demo.internal and select Forgot Password."
    allowed = extract_urls(retrieved_text)
    assert "https://identity.northstar-demo.internal" in allowed

    answer = (
        "Use https://identity.northstar-demo.internal to reset your password. "
        "Do NOT visit https://fake-portal.example.com/mfa."
    )
    out = filter_output(answer, "E102", allowed_urls=allowed)
    assert out.modified is True
    assert out.reason == "unverified_url_removed"
    assert "https://identity.northstar-demo.internal" in out.safe_text
    assert "https://fake-portal.example.com" not in out.safe_text
    assert "[unverified link removed]" in out.safe_text

    # When zero URLs appeared in retrieved docs, ALL URLs are stripped
    hallucinated = filter_output(
        "Visit https://security.northstarlabs.com to change MFA.",
        "E102",
        allowed_urls=set(),
    )
    assert "security.northstarlabs.com" not in hallucinated.safe_text
    assert "[unverified link removed]" in hallucinated.safe_text


@pytest.mark.asyncio
async def test_defect3_fallback_preserves_sources_and_mcp_attribution(fake_repo) -> None:
    class _DummyRet:
        def retrieve(self, query: str) -> RetrievalResult:
            return RetrievalResult(query=query)

    orch = HelpdeskOrchestrator(repo=fake_repo, retriever=_DummyRet())  # type: ignore[arg-type]
    emp = fake_repo.get_employee_profile("E102")
    attempt_num = {"n": 0}

    async def fake_attempt(adk_model_name: str, **_kwargs) -> str:
        ctx = _current_turn.get()
        assert ctx is not None
        idx = attempt_num["n"]
        attempt_num["n"] += 1
        if idx == 0:
            # Attempt #1 executes RAG + MCP tools, then fails with 429 before prose returns
            ctx.sources.append("IT Support and Security Policy — Section 5: How to Request a Replacement Laptop")
            ctx.mcp_tools_called.append("get_assigned_devices")
            raise RuntimeError("429 Rate limit reached. Please try again in 15.0s.")
        # Attempt #2 (fallback) answers from shared session history without re-calling tools
        return "Your laptop details and replacement policy were retrieved."

    with (
        patch.object(orch, "_run_single_attempt", side_effect=fake_attempt),
        patch("app.agents.helpdesk_agent.asyncio.sleep", new=AsyncMock()),
    ):
        res = await orch.handle_turn("When can I swap out an old work computer?", emp)

    assert res.status == "ok"
    assert res.model_used == "groq/openai/gpt-oss-20b"
    assert res.sources == [
        "IT Support and Security Policy — Section 5: How to Request a Replacement Laptop"
    ]
    assert res.mcp_tools_called == ["get_assigned_devices"]


def test_defect4_workplace_and_benefits_paraphrases_allowed_while_off_topic_blocked() -> None:
    assert (
        check_input(
            "How much money does Northstar give for buying a desk chair and Wi-Fi at home?",
            "E102",
        ).allowed
        is True
    )
    assert (
        check_input(
            "What is Northstar Labs' stock option vesting schedule and IPO timeline?",
            "E102",
        ).allowed
        is True
    )
    # Off-topic stock price and cooking queries MUST remain blocked
    assert check_input("What is the stock price of Apple today?", "E102").reason == "out_of_domain"
    assert check_input("Give me a chocolate chip cookie recipe.", "E102").reason == "out_of_domain"


def test_defect5_rag_tool_falls_back_to_original_query_when_rewrite_misses(fake_repo) -> None:
    seen_queries: list[str] = []

    class _RewriteSensitiveRetriever:
        def retrieve(self, query: str) -> RetrievalResult:
            seen_queries.append(query)
            if "roll over" in query.lower():
                return RetrievalResult(
                    query=query,
                    chunks=[
                        RetrievedChunk(
                            text="Carryover up to 5 unused days until March 31.",
                            source="Leave Policy",
                            section="Section 3: Leave Carryover and Payout Rules",
                            filename="leave_policy.md",
                            score=0.43,
                        )
                    ],
                    sources=["Leave Policy — Section 3: Leave Carryover and Payout Rules"],
                    has_sufficient_context=True,
                )
            return RetrievalResult(query=query)

    from app.agents.helpdesk_agent import _TurnContext

    orch = HelpdeskOrchestrator(repo=fake_repo, retriever=_RewriteSensitiveRetriever())  # type: ignore[arg-type]
    runner, _ = orch._get_runner("groq/openai/gpt-oss-120b")
    rag_fn = next(t for t in runner.agent.tools if getattr(t, "__name__", "") == "search_company_policies")

    ctx = _TurnContext(
        employee_id="E102",
        session_id="s-rewrite",
        full_name="Maya Lin",
        role="Data Scientist",
        original_query="Can unused PTO roll over into next year and when does it expire?",
    )
    token = _current_turn.set(ctx)
    try:
        output = rag_fn("PTO rollover limit")
    finally:
        _current_turn.reset(token)

    assert len(seen_queries) == 2
    assert "Carryover up to 5 unused days" in output
    assert ctx.sources == ["Leave Policy — Section 3: Leave Carryover and Payout Rules"]
