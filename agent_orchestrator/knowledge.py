"""Local Knowledge Base (runbooks, SLAs, and historical incident post-mortems) for the Agent Orchestrator."""

from dataclasses import dataclass


@dataclass(frozen=True)
class KnowledgeEntry:
    id: str
    title: str
    keywords: tuple[str, ...]
    content: str


KNOWLEDGE_BASE: list[KnowledgeEntry] = [
    KnowledgeEntry(
        id="kb-grid-lock",
        title="Post-Mortem: GRID_WORKER_LOCK_TIMEOUT in VAR_AGGREGATION",
        keywords=("stuck", "grid_worker_lock_timeout", "var_aggregation", "ccar", "stress_test_ccar", "lock"),
        content=(
            "Historical Incident (2026-11-18): `STRESS_TEST_CCAR` stalled in `VAR_AGGREGATION` on `risk-grid-04` "
            "due to an orphaned Redis distributed lock after a spot-node preemption. "
            "Remediation: Release lock `risk-grid-04` via Grid Ops CLI and restart step 5."
        ),
    ),
    KnowledgeEntry(
        id="kb-eq-greeks-sla",
        title="SLA & Bottleneck Guide: EOD_GREEKS_RISK (EQ_OPTIONS)",
        keywords=("greeks", "eod_greeks_risk", "dod", "slow", "pricing_valuation", "sla", "eq_options"),
        content=(
            "SLA Policy: `EOD_GREEKS_RISK` has a 35-minute (2100s) SLA. "
            "`PRICING_VALUATION` normally takes 420–620s; spikes >1200s typically indicate "
            "dividend-schedule recalibration or local-vol grid fallback on `EQ_INDEX_EXOTIC`."
        ),
    ),
    KnowledgeEntry(
        id="kb-cds-curve",
        title="Runbook: INTRADAY_CREDIT_EXP Curve Calibration Failures",
        keywords=("intraday_credit_exp", "curve_calibration", "curve_calibration_diverged", "cds", "r1", "r2"),
        content=(
            "When `CURVE_CALIBRATION` fails with `CURVE_CALIBRATION_DIVERGED`, trade-level re-runs cannot fix it "
            "because steps 4–6 were skipped. Wait for the CDS vendor curve hotfix and trigger a full batch re-run (`R2`)."
        ),
    ),
    KnowledgeEntry(
        id="kb-trade-versions",
        title="Policy: Trade-Level Re-Run Versioning (v1 -> v2 -> v3)",
        keywords=("rerun", "re-run", "trade", "version", "v2", "v3", "manual_patch", "eod_var_calc"),
        content=(
            "Trade executions are immutable per attempt. `AUTO_RETRY` runs automatically 5 minutes after `INITIAL`; "
            "`MANUAL_PATCH` requires analyst confirmation (enforced by the LangGraph Approval Gate) and creates `attempt_version + 1`."
        ),
    ),
]


def retrieve_knowledge(query: str, top_k: int = 2) -> list[KnowledgeEntry]:
    """Simple deterministic keyword-scoring retrieval over the local Knowledge Base."""
    q = query.lower()
    scored: list[tuple[int, KnowledgeEntry]] = []
    for entry in KNOWLEDGE_BASE:
        score = sum(1 for kw in entry.keywords if kw in q)
        if score > 0:
            scored.append((score, entry))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [entry for _, entry in scored[:top_k]]
