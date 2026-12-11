# Agent Orchestrator Architecture (LangGraph, DeepAgents, Skills & Knowledge)

This guide explains how the **Agent Orchestrator** (`agent_orchestrator/`) sits cleanly between the **React UI** and the **FastMCP Server**, while keeping the **FastAPI Domain API** and **SQLite** completely separate.

---

## 1. The 4-Layer Separation of Concerns

```mermaid
flowchart LR
    UI["1. React UI<br/>(frontend/)"] <-->|"SSE: tokens, traces, approvals"| AGENT["2. Agent Orchestrator<br/>(agent_orchestrator/)"]
    AGENT <-->|"ChatOpenAI"| LLM["Ollama qwen3:8b<br/>(:11434/v1)"]
    AGENT <-->|"langchain-mcp-adapters"| MCP["3. FastMCP Sidecar<br/>(mcp_server/)"]
    MCP -->|"httpx REST"| API["4. FastAPI Domain API<br/>(backend/app/routers/)"]
    API <--> DB[("SQLite<br/>risk_batches.db")]
```

| Layer | Owns | Does NOT Touch |
| :--- | :--- | :--- |
| **React UI** | Chat UX, Mermaid rendering, Approval buttons, Live Trace | SQL, LLM prompts, MCP JSON-RPC |
| **Agent Orchestrator** | Intent routing, Skills (`skills/*.md`), Knowledge, Workflow state, HITL `interrupt()` | SQLite tables, REST business logic |
| **FastMCP Server** | Tool/Resource/Prompt contracts over `stdio` or `streamable-http` | LLM selection, conversation memory |
| **FastAPI Domain API** | Risk Batch DB models, DoD math, trade re-run persistence | LLMs, Agents, MCP |

---

## 2. Three Switchable Agent Modes in the UI

You can switch between all three modes in the top header and run the **exact same query** to compare their **Live Trace**:

| Mode | File | How It Works | Best For |
| :--- | :--- | :--- | :--- |
| **LangGraph** (Default) | `agent_orchestrator/langgraph_agent.py` | Explicit `StateGraph`: loads Skill + Knowledge → calls `qwen3:8b` → executes MCP tools → pauses at `approval_gate` (`interrupt()`) before `rerun_failed_trades`. | Production-style workflows, predictable 8B behavior, Human-in-the-Loop gates |
| **DeepAgent** | `agent_orchestrator/deep_agent_runner.py` | Uses `create_deep_agent()` from `deepagents` (planning + virtual filesystem + middleware) wired to the same MCP tools. | Learning autonomous planning & agent harnesses |
| **Raw Host** | `backend/app/host/mcp_host.py` | Minimal `for` loop calling `mcp.ClientSession` + `AsyncOpenAI` directly without graph state or skills. | Baseline comparison to see what an Agent framework adds |

---

## 3. LangGraph Workflow & Human-in-the-Loop Flow

```mermaid
flowchart TD
    S([Start]) --> PC["prepare_context<br/>(Select Skill + Retrieve Knowledge)"]
    PC --> AG["agent_node<br/>(qwen3:8b + MCP Tools)"]
    AG -->|"No tool calls"| E([End / Stream Answer])
    AG -->|"Read-only MCP tool"| TN["tool_node<br/>(Execute via FastMCP)"]
    AG -->|"Mutating tool: rerun_failed_trades"| HITL["approval_gate<br/>(LangGraph interrupt)"]
    HITL -->|"User clicks Approve"| TN
    HITL -->|"User clicks Reject"| RJ["reject_node<br/>(Cancel tool call)"]
    TN --> AG
    RJ --> AG
```

### How Skills & Knowledge Work
- **Skills (`agent_orchestrator/skills/*.md`)**: Domain SOPs (`stuck-batch-triage.md`, `dod-regression-review.md`, `trade-rerun-remediation.md`, `workflow-visualization.md`). `select_skill_name()` picks the matching SOP so only relevant instructions enter the prompt.
- **Knowledge (`agent_orchestrator/knowledge.py`)**: Local incident post-mortems, SLA policies, and runbooks retrieved deterministically via `retrieve_knowledge(query)` before the LLM runs.
