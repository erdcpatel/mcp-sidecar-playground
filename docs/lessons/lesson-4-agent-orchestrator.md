# Lesson 4: Agent Orchestrators (LangGraph, DeepAgents & Harnesses)

> **Reading time:** ~6 min · **Level:** Intermediate · **Focus:** `StateGraph`, Skills, Knowledge, Agent Harnesses & HITL `interrupt()`

Once you have MCP servers exposing tools, **something** has to sit between the user and MCP to manage reasoning, state, workflows, and safety. That is the **Agent Orchestrator**.

---

## 1. Raw Loop vs. Framework vs. Agent Harness

Think of building an AI system like building a car:

| Concept | Analogy | Example in This Repo | What It Gives You |
| :--- | :--- | :--- | :--- |
| **LLM (`qwen3:8b`)** | **The Engine** | Ollama `:11434/v1` | Predicts text and tool-call JSON; stateless on its own. |
| **Raw Host** | **Bare Engine + Wire** | `backend/app/host/mcp_host.py` | Minimal `for` loop calling `mcp.ClientSession`. No skills, no memory, no approval gates. |
| **Agent Framework (`LangGraph`)** | **Chassis & Wiring** | `agent_orchestrator/langgraph_agent.py` | Stateful directed graphs (`StateGraph`), checkpointers, and `interrupt()` for Human-in-the-Loop gates. |
| **Agent Harness (`DeepAgents`)** | **Ready-to-Drive Vehicle** | `agent_orchestrator/deep_agent_runner.py` | Batteries-included wrapper (`create_deep_agent`) bundling planning checklists, virtual filesystem, and middleware. |

---

## 2. Inside the LangGraph Workflow

LangGraph models an investigation as an explicit graph of nodes and conditional edges:

```mermaid
flowchart TD
    S([Start]) --> PC["prepare_context<br/>(Load Skill + Retrieve Knowledge)"]
    PC --> AG["agent_node<br/>(qwen3:8b + 14 MCP Tools)"]
    AG -->|"No tool calls"| E([End])
    AG -->|"Read-only tool"| TN["tool_node"]
    AG -->|"Mutating tool: release_grid_lock / rerun_failed_trades"| HITL["approval_gate<br/>(LangGraph interrupt)"]
    HITL -->|"Approve"| TN
    HITL -->|"Reject"| RJ["reject_node"]
    TN --> AG
    RJ --> AG
```

### Three Key Concepts Demonstrated

1. **Skills (`agent_orchestrator/skills/*.md`)**: Instead of stuffing every instruction into one huge system prompt, `prepare_context` routes the query to *only* the matching SOP playbook (e.g., `dod-regression-review.md` or `cross-system-remediation.md`).
2. **Knowledge (`agent_orchestrator/knowledge.py`)**: Retrieves relevant SLA policies and historical incident post-mortems before the LLM runs.
3. **Human-in-the-Loop (`interrupt()`)**: When `qwen3:8b` proposes a mutating tool (`release_grid_lock` or `rerun_failed_trades`), `approval_gate` freezes the graph in `_CHECKPOINTER` (`MemorySaver`) and waits for human approval via `Command(resume=...)`.

---

!!! tip "Try It Live (Optional)"
    1. Switch the **Agent** toggle in the UI header between **Raw Host**, **LangGraph**, and **DeepAgent**, and run the same prompt to compare their **Live Trace** events.
    2. In **LangGraph** mode, ask: *"Release the orphaned lock risk-grid-04 and re-run only the auto-recoverable failed trades in RUN-20261210-EOD_VAR_CALC-R1."* — observe the **Approval Required** card pause execution!

---

**Next:** [Lesson 5: React UI, SSE Streaming & Live Visualization](lesson-5-ui-and-streaming.md)
