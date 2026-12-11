from agent_orchestrator.knowledge import retrieve_knowledge
from agent_orchestrator.langgraph_agent import load_skill_text, select_skill_name


def test_skill_routing_and_loading():
    assert select_skill_name("Show me the workflow diagram for STRESS_TEST_CCAR") == "workflow-visualization"
    assert select_skill_name("Compare EOD_GREEKS_RISK Day-over-Day") == "dod-regression-review"
    assert select_skill_name("Check trade TRD-IR0010 v2 rerun history") == "trade-rerun-remediation"
    assert select_skill_name("Summarize today's stuck batches") == "stuck-batch-triage"

    text = load_skill_text("workflow-visualization")
    assert "get_batch_workflow_diagram" in text


def test_knowledge_retrieval():
    hits = retrieve_knowledge("Why is STRESS_TEST_CCAR stuck with GRID_WORKER_LOCK_TIMEOUT?")
    assert len(hits) >= 1
    assert hits[0].id == "kb-grid-lock"

    dod_hits = retrieve_knowledge("Compare EOD_GREEKS_RISK DoD pricing_valuation slowdown")
    assert any(h.id == "kb-eq-greeks-sla" for h in dod_hits)
