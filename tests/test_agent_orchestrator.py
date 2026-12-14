import asyncio
import json
from typing import Any

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.checkpoint.memory import MemorySaver

from agent_orchestrator.knowledge import retrieve_knowledge
from agent_orchestrator.langgraph_agent import (
    load_skill_text,
    resume_langgraph_approval,
    select_skill_name,
    stream_langgraph_chat,
)


class _FakeTool:
    def __init__(self, name: str, result: Any, delay_sec: float = 0.0):
        self.name = name
        self._result = result
        self._delay_sec = delay_sec
        self.invocations: list[dict[str, Any]] = []

    async def ainvoke(self, args: dict[str, Any]) -> Any:
        self.invocations.append(args)
        if self._delay_sec:
            await asyncio.sleep(self._delay_sec)
        return self._result


class _ScriptedLLM:
    """Deterministic fake ChatModel supporting bind_tools() and scripted AIMessage responses."""

    def __init__(self, responses: list[AIMessage], delay_sec: float = 0.0):
        self._responses = list(responses)
        self._delay_sec = delay_sec
        self.seen_calls: list[list[Any]] = []

    def bind_tools(self, _tools: list[Any]) -> "_ScriptedLLM":
        return self

    async def ainvoke(self, messages: list[Any]) -> AIMessage:
        self.seen_calls.append(messages)
        if self._delay_sec:
            await asyncio.sleep(self._delay_sec)
        return self._responses.pop(0)


async def _collect_sse(gen) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    async for raw in gen:
        lines = raw.strip().splitlines()
        ev_type = lines[0].replace("event: ", "")
        ev_data = json.loads(lines[1].replace("data: ", ""))
        events.append((ev_type, ev_data))
    return events


def test_skill_routing_and_loading():
    assert select_skill_name("Show me the workflow diagram for STRESS_TEST_CCAR") == "workflow-visualization"
    assert select_skill_name("Compare EOD_GREEKS_RISK Day-over-Day") == "dod-regression-review"
    assert select_skill_name("Check trade TRD-IR0010 v2 rerun history") == "trade-rerun-remediation"
    assert select_skill_name("Check upstream grid locks and remediate") == "cross-system-remediation"
    assert select_skill_name("Summarize today's stuck batches") == "stuck-batch-triage"

    text = load_skill_text("workflow-visualization")
    assert "get_batch_workflow_diagram" in text


def test_knowledge_retrieval():
    hits = retrieve_knowledge("Why is STRESS_TEST_CCAR stuck with GRID_WORKER_LOCK_TIMEOUT?")
    assert len(hits) >= 1
    assert hits[0].id == "kb-grid-lock"

    dod_hits = retrieve_knowledge("Compare EOD_GREEKS_RISK DoD pricing_valuation slowdown")
    assert any(h.id == "kb-eq-greeks-sla" for h in dod_hits)


@pytest.mark.anyio
async def test_langgraph_attach_resources_and_trace_durations():
    fake_tool = _FakeTool("get_daily_summary", {"business_date": "2026-12-10", "total_runs": 5}, delay_sec=0.02)
    fake_llm = _ScriptedLLM(
        [
            AIMessage(content="", tool_calls=[{"id": "tc1", "name": "get_daily_summary", "args": {}}]),
            AIMessage(content="Summary ready: 5 runs on 2026-12-10."),
        ],
        delay_sec=0.02,
    )

    async def fake_reader(uri: str, _transport: str) -> dict[str, Any]:
        return {"uri": uri, "content": "GRID_WORKER_LOCK_TIMEOUT -> Release lock"}

    events = await _collect_sse(
        stream_langgraph_chat(
            messages=[{"role": "user", "content": "Summarize today's batches"}],
            attach_resources=["risk://failure-codes"],
            llm=fake_llm,
            mcp_tools=[fake_tool],
            resource_reader=fake_reader,
            checkpointer=MemorySaver(),
        )
    )

    traces = [d for t, d in events if t == "trace"]
    res_traces = [tr for tr in traces if tr["type"] == "resource_read"]
    assert len(res_traces) == 1
    assert res_traces[0]["payload"]["uri"] == "risk://failure-codes"

    # Verify attached resource content entered the SystemMessage
    sys_msg = fake_llm.seen_calls[0][0]
    assert isinstance(sys_msg, SystemMessage)
    assert "GRID_WORKER_LOCK_TIMEOUT -> Release lock" in sys_msg.content

    # Verify real measured durations (not hardcoded 0)
    tool_result_traces = [tr for tr in traces if tr["type"] == "mcp_tool_result"]
    assert len(tool_result_traces) == 1
    assert tool_result_traces[0]["duration_ms"] >= 10

    llm_resp_traces = [tr for tr in traces if tr["type"] == "llm_response"]
    assert len(llm_resp_traces) == 1
    assert llm_resp_traces[0]["duration_ms"] >= 10


@pytest.mark.anyio
async def test_langgraph_multi_turn_preserves_history():
    saver = MemorySaver()
    llm_turn1 = _ScriptedLLM([AIMessage(content="EOD_VAR_CALC has 3 failed trades.")])
    events1 = await _collect_sse(
        stream_langgraph_chat(
            messages=[{"role": "user", "content": "Which trades failed in EOD_VAR_CALC?"}],
            llm=llm_turn1,
            mcp_tools=[],
            checkpointer=saver,
        )
    )
    done1 = next(d for t, d in events1 if t == "done")
    tid = done1["thread_id"]
    assert tid

    llm_turn2 = _ScriptedLLM([AIMessage(content="Those 3 trades are TRD-IR0052, TRD-IR0063, TRD-IR0071.")])
    await _collect_sse(
        stream_langgraph_chat(
            messages=[
                {"role": "user", "content": "Which trades failed in EOD_VAR_CALC?"},
                {"role": "assistant", "content": "EOD_VAR_CALC has 3 failed trades."},
                {"role": "user", "content": "List their IDs."},
            ],
            thread_id=tid,
            llm=llm_turn2,
            mcp_tools=[],
            checkpointer=saver,
        )
    )

    seen_turn2 = llm_turn2.seen_calls[0]
    human_msgs = [m.content for m in seen_turn2 if isinstance(m, HumanMessage)]
    assert human_msgs == ["Which trades failed in EOD_VAR_CALC?", "List their IDs."]


@pytest.mark.anyio
async def test_langgraph_hitl_approval_and_rejection():
    # 1. Approve flow
    saver_approve = MemorySaver()
    release_tool = _FakeTool("release_grid_lock", {"lock_id": "risk-grid-04", "released": True})
    llm_approve = _ScriptedLLM(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "tc_rel", "name": "release_grid_lock", "args": {"lock_id": "risk-grid-04"}}],
            ),
            AIMessage(content="Lock risk-grid-04 has been released."),
        ]
    )

    pause_events = await _collect_sse(
        stream_langgraph_chat(
            messages=[{"role": "user", "content": "Release lock risk-grid-04"}],
            llm=llm_approve,
            mcp_tools=[release_tool],
            checkpointer=saver_approve,
        )
    )
    approval_ev = next((d for t, d in pause_events if t == "approval_required"), None)
    assert approval_ev is not None
    assert approval_ev["tool_calls"][0]["name"] == "release_grid_lock"
    assert len(release_tool.invocations) == 0

    resume_events = await _collect_sse(
        resume_langgraph_approval(
            thread_id=approval_ev["thread_id"],
            approved=True,
            llm=llm_approve,
            mcp_tools=[release_tool],
            checkpointer=saver_approve,
        )
    )
    assert len(release_tool.invocations) == 1
    tokens = [d["content"] for t, d in resume_events if t == "token"]
    assert tokens == ["Lock risk-grid-04 has been released."]

    # 2. Reject flow
    saver_reject = MemorySaver()
    rerun_tool = _FakeTool("rerun_failed_trades", {"rerun_count": 3})
    llm_reject = _ScriptedLLM(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "tc_rr", "name": "rerun_failed_trades", "args": {"batch_run_id": "RUN-1"}}
                ],
            ),
            AIMessage(content="Understood, cancelled the trade re-run."),
        ]
    )

    pause_events_2 = await _collect_sse(
        stream_langgraph_chat(
            messages=[{"role": "user", "content": "Re-run failed trades in RUN-1"}],
            llm=llm_reject,
            mcp_tools=[rerun_tool],
            checkpointer=saver_reject,
        )
    )
    approval_ev_2 = next(d for t, d in pause_events_2 if t == "approval_required")

    reject_events = await _collect_sse(
        resume_langgraph_approval(
            thread_id=approval_ev_2["thread_id"],
            approved=False,
            llm=llm_reject,
            mcp_tools=[rerun_tool],
            checkpointer=saver_reject,
        )
    )
    assert len(rerun_tool.invocations) == 0
    tokens_2 = [d["content"] for t, d in reject_events if t == "token"]
    assert tokens_2 == ["Understood, cancelled the trade re-run."]
