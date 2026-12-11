# Lesson 5: React UI, SSE Streaming & Live Visualization

> **Reading time:** ~4 min · **Level:** Intermediate · **Focus:** Server-Sent Events (SSE), live traces & deterministic Mermaid rendering

In Lessons 1–4, we covered **MCP Primitives**, **Transports**, **FastMCP Sidecars**, and **Agent Orchestrators**.
This final lesson explains how the frontend turns slow multi-turn local LLM calls into a transparent, interactive cockpit.

---

## 1. Why Server-Sent Events (SSE)?

A local 8B model executing 2–3 MCP tool calls can take 20–60 seconds. A standard `POST` request would leave the user staring at a frozen spinner.

With **SSE (`text/event-stream`)**, FastAPI pushes structured events incrementally over a single HTTP response:

| SSE `event:` | When Emitted | What the UI Does |
| :--- | :--- | :--- |
| `trace` | On every MCP connect, tool discovery, skill load, knowledge hit, graph node, or tool call | Appends a color-coded card to **Live Trace** with latency and formatted JSON |
| `approval_required` | When LangGraph hits `approval_gate` (`interrupt()`) | Displays the **Approve & Execute / Reject** card |
| `token` | When the LLM produces its final answer | Renders formatted markdown tables and Mermaid SVGs |
| `done` / `error` | At completion or failure | Stops streaming and refreshes the **Risk Data** tab |

---

## 2. Deterministic Diagrams + Client-Side Mermaid Rendering

1. Asking a small 8B model to invent Mermaid flowchart syntax from scratch often produces broken syntax.
2. Instead, FastMCP's `get_batch_workflow_diagram` builds a **valid, color-coded `flowchart LR`** deterministically from SQLite `BatchStep` rows.
3. The React `MarkdownContent` component intercepts ` ```mermaid ` code fences and passes them to `MermaidBlock.tsx`, which calls `mermaid.render()` to display a live dark-themed `<svg>` directly inside the chat bubble.

---

## 3. Single-App Serving

- **Development**: Vite runs on `:5173` with hot-reload, proxying `/api/*` to FastAPI on `:8000`.
- **Demo / Production**: `npm run build` outputs static assets to `frontend/dist/`, and FastAPI mounts `frontend/dist/` at `/`—so one `uvicorn` process serves the UI, REST APIs, and SSE streams together.

---

!!! tip "Try It Live (Optional)"
    Click **"Show me the workflow diagram for RUN-20261210-STRESS_TEST_CCAR-R1 and where it is stuck."** in the UI, then open the **Risk Data** tab and click `STRESS_TEST_CCAR` to compare the Mermaid SVG against the expandable 6-step pipeline.

---

**Congratulations!** You have completed the core learning path. Explore **[Use Case: Multi-Server Self-Healing](../usecase-multi-server-self-healing.md)** or **[Demo & Validation Guide](../demo-guide.md)** next.
