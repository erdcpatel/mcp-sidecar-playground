# MCP Sidecar Playground

A **100% local, hands-on learning playground** for mastering the **Model Context Protocol (MCP)**, **FastMCP**, **LangGraph**, **DeepAgents**, and **Ollama (`qwen3:8b`)**—modeled around a realistic **Daily Batch Finance Risk Calculations** domain.

Whether you are **reading the theory online** or **running the app locally**, this guide takes you from first principles to multi-server agentic workflows.

---

## 4-Layer Architecture at a Glance

```mermaid
flowchart LR
    UI["1. React UI"] <-->|"SSE (Tokens, Traces, Approvals)"| AGENT["2. Agent Orchestrator (LangGraph / DeepAgents)"]
    AGENT <-->|"ChatOpenAI"| LLM["Ollama (qwen3:8b)"]
    AGENT <-->|"MultiServerMCPClient"| MCP["3. 3 FastMCP Sidecars (14 Tools, 3 Resources, 2 Prompts)"]
    MCP -->|"HTTP REST"| API["4. FastAPI Domain API"]
    API <--> DB[("SQLite (risk_batches.db)")]
```

---

## Live Capabilities Showcase

<div class="sl-showcase-grid">

![1. LangGraph DoD Analysis](images/01-langgraph-dod-analysis.png)

![2. Workflow Mermaid Diagram](images/02-workflow-diagram-and-pipeline.png)

![3. HITL Approval Gate](images/03-hitl-approval-gate.png)

</div>

---

## Where to Start?

<div class="sl-entry-grid">
  <a class="sl-entry-card" href="/mcp-sidecar-playground/lessons/lesson-0-mental-model/">
    <strong>1. Learning Path (Lessons 0–6)</strong>
    <span>Start from zero—theory first, with optional Try It Live labs and a Capstone Design Blueprint.</span>
  </a>
  <a class="sl-entry-card" href="/mcp-sidecar-playground/architecture/">
    <strong>2. Architecture & Use Cases</strong>
    <span>Explore the 4-layer separation, LangGraph/DeepAgents orchestrator, and multi-server flows.</span>
  </a>
  <a class="sl-entry-card" href="/mcp-sidecar-playground/demo-guide/">
    <strong>3. Demo & Supported Queries</strong>
    <span>Run the 6-scene demo script with copy-paste prompts and ground-truth validation numbers.</span>
  </a>
</div>
