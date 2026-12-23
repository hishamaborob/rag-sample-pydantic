import httpx
from contracts import EvalCase
from eval_runner.rag_triad import CONTEXT_RELEVANCE_PROMPT, build_judge_agent
from eval_runner.runner import EvalRunner
from providers import StaticPromptProvider, build_pydantic_ai_model

CASE = EvalCase(
    case_id="case-1",
    question="What error code appears for a VPN handshake failure?",
    expected_chunk_ids=["engineering--vpn_troubleshooting_runbook-struct-3"],
    expected_answer="ERR-VPN-712",
    role="engineering",
)


async def test_retrieval_only_run_computes_recall_and_mrr(ScriptedRetrievalClient) -> None:
    client = ScriptedRetrievalClient(
        ["other-chunk", "engineering--vpn_troubleshooting_runbook-struct-3"]
    )
    runner = EvalRunner(retrieval_client=client, top_k=10)

    report = await runner.run([CASE])

    assert len(report.case_results) == 1
    result = report.case_results[0]
    assert result.recall_at_k == 1.0
    assert result.reciprocal_rank == 0.5  # expected chunk is 2nd in the ranked list
    assert result.context_relevance is None
    assert report.mean_recall_at_k == 1.0


async def test_retrieval_only_run_with_a_miss(ScriptedRetrievalClient) -> None:
    client = ScriptedRetrievalClient(["irrelevant-chunk"])
    runner = EvalRunner(retrieval_client=client, top_k=10)

    report = await runner.run([CASE])

    assert report.case_results[0].recall_at_k == 0.0
    assert report.case_results[0].reciprocal_rank == 0.0


async def test_generation_run_scores_rag_triad_via_mocked_rag_api(ScriptedRetrievalClient) -> None:
    client = ScriptedRetrievalClient(["engineering--vpn_troubleshooting_runbook-struct-3"])

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "answer_id": "trace-1",
                "answer": "The error code is ERR-VPN-712.",
                "citations": [{"snippet": "ERR-VPN-712 handshake failure"}],
                "guardrail_flags": [],
                "latency_ms": {},
            },
        )

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://test")
    model = build_pydantic_ai_model(use_mock=True)
    runner = EvalRunner(
        retrieval_client=client,
        http_client=http_client,
        context_relevance_agent=build_judge_agent(
            model, CONTEXT_RELEVANCE_PROMPT, StaticPromptProvider()
        ),
        faithfulness_agent=build_judge_agent(
            model, CONTEXT_RELEVANCE_PROMPT, StaticPromptProvider()
        ),
        answer_relevance_agent=build_judge_agent(
            model, CONTEXT_RELEVANCE_PROMPT, StaticPromptProvider()
        ),
    )

    report = await runner.run([CASE])
    await http_client.aclose()

    result = report.case_results[0]
    assert result.generation_error is None
    assert result.trace_id == "trace-1"
    assert result.context_relevance is not None
    assert result.faithfulness is not None
    assert result.answer_relevance is not None
    assert report.mean_context_relevance is not None


async def test_generation_run_records_error_without_failing_retrieval_metrics(
    ScriptedRetrievalClient,
) -> None:
    client = ScriptedRetrievalClient(["engineering--vpn_troubleshooting_runbook-struct-3"])

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"detail": "boom"})

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://test")
    model = build_pydantic_ai_model(use_mock=True)
    runner = EvalRunner(
        retrieval_client=client,
        http_client=http_client,
        context_relevance_agent=build_judge_agent(
            model, CONTEXT_RELEVANCE_PROMPT, StaticPromptProvider()
        ),
        faithfulness_agent=build_judge_agent(
            model, CONTEXT_RELEVANCE_PROMPT, StaticPromptProvider()
        ),
        answer_relevance_agent=build_judge_agent(
            model, CONTEXT_RELEVANCE_PROMPT, StaticPromptProvider()
        ),
    )

    report = await runner.run([CASE])
    await http_client.aclose()

    result = report.case_results[0]
    assert result.generation_error is not None
    assert result.context_relevance is None
    assert result.recall_at_k == 1.0  # retrieval metrics are unaffected by the generation failure


async def test_case_without_an_answer_gets_its_own_trace(
    ScriptedRetrievalClient, record_spans
) -> None:
    spans = record_spans()
    runner = EvalRunner(retrieval_client=ScriptedRetrievalClient([]))

    report = await runner.run([CASE, CASE])

    trace_ids = [r.trace_id for r in report.case_results]
    assert trace_ids == [f"{s.context.trace_id:032x}" for s in spans() if s.name == "eval_case"]
    assert len(set(trace_ids)) == 2
