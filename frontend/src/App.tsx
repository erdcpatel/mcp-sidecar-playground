import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Activity,
  Bot,
  ChevronDown,
  ChevronRight,
  Cpu,
  Database,
  FileText,
  Layers,
  RefreshCw,
  Send,
  Sparkles,
  Square,
  Terminal,
  Trash2,
  User,
  Wrench,
} from "lucide-react";
import { MermaidBlock } from "./MermaidBlock";
import type {
  BatchRunSummary,
  BatchStep,
  ChatMessage,
  DailySummary,
  McpCapabilities,
  OrchestratorMode,
  PendingApproval,
  TraceEvent,
  TransportMode,
} from "./types";

const STARTER_PROMPTS = [
  "Diagnose today's stuck STRESS_TEST_CCAR and failed EOD_VAR_CALC, check upstream grid locks and market data feeds, and remediate what is safe.",
  "Show me the workflow diagram for RUN-20261210-STRESS_TEST_CCAR-R1 and where it is stuck.",
  "Compare EOD_GREEKS_RISK Day-over-Day and find which sub-step slowed down.",
  "In EOD_VAR_CALC today, which trades failed and which succeeded in v2 re-run?",
];

const AVAILABLE_RESOURCES = ["risk://glossary", "risk://failure-codes"];

function StatusBadge({ status }: { status: string }) {
  const colors: Record<string, string> = {
    COMPLETED: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
    PARTIAL_SUCCESS: "bg-amber-500/15 text-amber-300 border-amber-500/30",
    FAILED: "bg-rose-500/15 text-rose-300 border-rose-500/30",
    STUCK: "bg-purple-500/15 text-purple-300 border-purple-500/30",
  };
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium border ${
        colors[status] ?? "bg-slate-700 text-slate-200 border-slate-600"
      }`}
    >
      {status}
    </span>
  );
}

function TraceBadge({ type }: { type: TraceEvent["type"] }) {
  const styles: Record<TraceEvent["type"], string> = {
    mcp_connect: "bg-sky-500/20 text-sky-300 border-sky-500/30",
    tools_list: "bg-indigo-500/20 text-indigo-300 border-indigo-500/30",
    resource_read: "bg-teal-500/20 text-teal-300 border-teal-500/30",
    skill_loaded: "bg-violet-500/20 text-violet-300 border-violet-500/30",
    knowledge_hit: "bg-lime-500/20 text-lime-300 border-lime-500/30",
    graph_node: "bg-slate-600/30 text-slate-200 border-slate-500/40",
    llm_request: "bg-amber-500/20 text-amber-300 border-amber-500/30",
    llm_response: "bg-emerald-500/20 text-emerald-300 border-emerald-500/30",
    mcp_tool_call: "bg-fuchsia-500/20 text-fuchsia-300 border-fuchsia-500/30",
    mcp_tool_result: "bg-cyan-500/20 text-cyan-300 border-cyan-500/30",
  };
  return (
    <span className={`px-2 py-0.5 rounded text-[11px] font-mono border ${styles[type]}`}>
      {type}
    </span>
  );
}

function formatTracePayload(payload: Record<string, unknown>): string {
  const formatted: Record<string, unknown> = { ...payload };
  if (typeof formatted.preview === "string") {
    try {
      formatted.preview = JSON.parse(formatted.preview);
    } catch {
      // keep raw string if truncated or non-JSON
    }
  }
  return JSON.stringify(formatted, null, 2);
}

function MarkdownContent({ content }: { content: string }) {
  return (
    <div className="space-y-2.5 text-sm leading-relaxed text-slate-200">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          h1: ({ children }) => <h1 className="text-base font-bold text-white mt-3 mb-1">{children}</h1>,
          h2: ({ children }) => <h2 className="text-sm font-bold text-indigo-200 mt-3 mb-1">{children}</h2>,
          h3: ({ children }) => <h3 className="text-sm font-semibold text-indigo-300 mt-2.5 mb-1">{children}</h3>,
          h4: ({ children }) => <h4 className="text-xs font-semibold text-slate-100 mt-2 mb-0.5">{children}</h4>,
          p: ({ children }) => <p className="leading-relaxed">{children}</p>,
          ul: ({ children }) => <ul className="list-disc pl-5 space-y-1">{children}</ul>,
          ol: ({ children }) => <ol className="list-decimal pl-5 space-y-1">{children}</ol>,
          li: ({ children }) => <li className="text-slate-200">{children}</li>,
          hr: () => <hr className="border-slate-700 my-2.5" />,
          strong: ({ children }) => <strong className="font-semibold text-white">{children}</strong>,
          code: ({ children, className }) => {
            const raw = String(children).replace(/\n$/, "");
            if (className === "language-mermaid") {
              return <MermaidBlock code={raw} />;
            }
            const isBlock = Boolean(className);
            return isBlock ? (
              <code className="block bg-slate-950 border border-slate-800 rounded-lg p-3 text-xs font-mono text-emerald-300 overflow-x-auto">
                {children}
              </code>
            ) : (
              <code className="px-1.5 py-0.5 rounded bg-slate-800 text-indigo-300 font-mono text-xs">
                {children}
              </code>
            );
          },
          table: ({ children }) => (
            <div className="overflow-x-auto my-2 rounded-lg border border-slate-700">
              <table className="w-full text-xs text-left border-collapse">{children}</table>
            </div>
          ),
          thead: ({ children }) => <thead className="bg-slate-800/90 text-slate-200">{children}</thead>,
          th: ({ children }) => <th className="px-3 py-2 font-semibold border-b border-slate-700">{children}</th>,
          td: ({ children }) => <td className="px-3 py-1.5 border-b border-slate-800/80">{children}</td>,
          tr: ({ children }) => <tr className="even:bg-slate-900/40">{children}</tr>,
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}

export default function App() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [transport, setTransport] = useState<TransportMode>("stdio");
  const [mode, setMode] = useState<OrchestratorMode>("langgraph");
  const [model, setModel] = useState("qwen3:8b");
  const [attachedResources, setAttachedResources] = useState<string[]>(["risk://failure-codes"]);
  const [traces, setTraces] = useState<TraceEvent[]>([]);
  const [threadId, setThreadId] = useState<string | null>(null);
  const [pendingApproval, setPendingApproval] = useState<PendingApproval | null>(null);
  const [rightTab, setRightTab] = useState<"trace" | "capabilities" | "data">("trace");
  const [capabilities, setCapabilities] = useState<McpCapabilities | null>(null);
  const [capError, setCapError] = useState<string | null>(null);
  const [resourcePreview, setResourcePreview] = useState<{ uri: string; content: string } | null>(null);
  const [summary, setSummary] = useState<DailySummary | null>(null);
  const [expandedRunId, setExpandedRunId] = useState<string | null>(null);
  const [expandedSteps, setExpandedSteps] = useState<Record<string, BatchStep[]>>({});

  const chatEndRef = useRef<HTMLDivElement | null>(null);
  const rightPaneRef = useRef<HTMLDivElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isStreaming]);

  const loadCapabilities = async (selectedTransport: TransportMode) => {
    setCapError(null);
    try {
      const res = await fetch(`/api/v1/mcp/capabilities?transport=${selectedTransport}`);
      if (!res.ok) throw new Error(await res.text());
      setCapabilities(await res.json());
    } catch (err) {
      setCapError(err instanceof Error ? err.message : "Failed to load MCP capabilities");
    }
  };

  const loadSummary = async () => {
    try {
      const res = await fetch("/api/v1/summary");
      if (res.ok) setSummary(await res.json());
    } catch {
      // ignore initial load errors
    }
  };

  useEffect(() => {
    loadCapabilities(transport);
  }, [transport]);

  useEffect(() => {
    loadSummary();
  }, []);

  const toggleResource = (uri: string) => {
    setAttachedResources((prev) =>
      prev.includes(uri) ? prev.filter((r) => r !== uri) : [...prev, uri]
    );
  };

  const inspectResource = async (uri: string) => {
    try {
      const res = await fetch(
        `/api/v1/mcp/resources/read?uri=${encodeURIComponent(uri)}&transport=${transport}`
      );
      if (res.ok) setResourcePreview(await res.json());
    } catch {
      // ignore
    }
  };

  const toggleRunSteps = async (run: BatchRunSummary) => {
    if (expandedRunId === run.batch_run_id) {
      setExpandedRunId(null);
      return;
    }
    setExpandedRunId(run.batch_run_id);
    if (!expandedSteps[run.batch_run_id]) {
      try {
        const res = await fetch(`/api/v1/batches/${run.batch_run_id}/steps`);
        if (res.ok) {
          const steps: BatchStep[] = await res.json();
          setExpandedSteps((prev) => ({ ...prev, [run.batch_run_id]: steps }));
        }
      } catch {
        // ignore
      }
    }
  };

  const stopStreaming = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setIsStreaming(false);
  };

  const consumeSseStream = async (response: Response) => {
    if (!response.body) throw new Error("No response stream from server");
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let currentEvent = "message";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const parts = buffer.split("\n\n");
      buffer = parts.pop() ?? "";

      for (const chunk of parts) {
        const lines = chunk.split("\n");
        let dataLine = "";
        for (const line of lines) {
          if (line.startsWith("event: ")) currentEvent = line.slice(7).trim();
          if (line.startsWith("data: ")) dataLine = line.slice(6);
        }
        if (!dataLine) continue;
        const payload = JSON.parse(dataLine);

        if (currentEvent === "trace") {
          if (payload.type === "mcp_connect" && typeof payload.payload?.thread_id === "string") {
            setThreadId(payload.payload.thread_id);
          }
          setTraces((prev) => [
            ...prev,
            {
              id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
              type: payload.type,
              duration_ms: payload.duration_ms ?? 0,
              payload: payload.payload ?? {},
            },
          ]);
        } else if (currentEvent === "approval_required") {
          if (typeof payload.thread_id === "string") {
            setThreadId(payload.thread_id);
          }
          setPendingApproval(payload as PendingApproval);
        } else if (currentEvent === "token") {
          setMessages((prev) => [...prev, { role: "assistant", content: payload.content }]);
        } else if (currentEvent === "done") {
          if (typeof payload.thread_id === "string") {
            setThreadId(payload.thread_id);
          }
        } else if (currentEvent === "error") {
          setMessages((prev) => [
            ...prev,
            { role: "assistant", content: `⚠️ **Error**: ${payload.message}` },
          ]);
        }
      }
    }
  };

  const handleApproval = async (approved: boolean) => {
    if (!pendingApproval || isStreaming) return;
    const req = pendingApproval;
    setPendingApproval(null);
    setIsStreaming(true);

    const controller = new AbortController();
    abortRef.current = controller;
    try {
      const response = await fetch("/api/v1/chat/approve", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({
          thread_id: req.thread_id,
          approved,
          model,
          transport,
        }),
      });
      await consumeSseStream(response);
      loadSummary();
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: `⚠️ **Approval Error**: ${err instanceof Error ? err.message : String(err)}`,
        },
      ]);
    } finally {
      abortRef.current = null;
      setIsStreaming(false);
    }
  };

  const sendMessage = async (textOverride?: string) => {
    const content = (textOverride ?? input).trim();
    if (!content || isStreaming) return;

    const nextMessages: ChatMessage[] = [...messages, { role: "user", content }];
    setMessages(nextMessages);
    if (!textOverride) setInput("");
    setIsStreaming(true);
    setPendingApproval(null);
    setTraces([]);
    setRightTab("trace");

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const response = await fetch("/api/v1/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({
          messages: nextMessages,
          model,
          transport,
          mode,
          thread_id: threadId,
          attach_resources: attachedResources,
        }),
      });
      await consumeSseStream(response);
      loadSummary();
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        setMessages((prev) => [...prev, { role: "assistant", content: "*Cancelled by user.*" }]);
      } else {
        setMessages((prev) => [
          ...prev,
          {
            role: "assistant",
            content: `⚠️ **Connection Error**: ${err instanceof Error ? err.message : String(err)}`,
          },
        ]);
      }
    } finally {
      abortRef.current = null;
      setIsStreaming(false);
    }
  };

  return (
    <div className="h-screen flex flex-col bg-slate-950 text-slate-100">
      {/* Header */}
      <header className="border-b border-slate-800 bg-slate-900/70 px-5 py-3 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="p-2 rounded-lg bg-indigo-500/20 border border-indigo-500/30 text-indigo-300">
            <Cpu className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-base font-semibold tracking-tight">MCP Sidecar Playground</h1>
            <p className="text-xs text-slate-400">
              FastMCP + FastAPI + Local Ollama ({model}) • Daily Risk Batch Lab
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3 text-xs">
          {/* Orchestrator Mode Switcher */}
          <div className="flex items-center gap-1 bg-slate-900 border border-slate-700 rounded-lg p-1">
            <span className="px-2 text-slate-400">Agent:</span>
            {(
              [
                { id: "langgraph", label: "LangGraph" },
                { id: "deepagent", label: "DeepAgent" },
                { id: "raw", label: "Raw Host" },
              ] as { id: OrchestratorMode; label: string }[]
            ).map((opt) => (
              <button
                key={opt.id}
                onClick={() => {
                  setMode(opt.id);
                  setThreadId(null);
                  setPendingApproval(null);
                }}
                className={`px-2 py-1 rounded-md font-medium transition ${
                  mode === opt.id
                    ? "bg-violet-600 text-white"
                    : "text-slate-300 hover:bg-slate-800"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          {/* Transport Toggle */}
          <div className="flex items-center gap-1.5 bg-slate-900 border border-slate-700 rounded-lg p-1">
            <span className="px-2 text-slate-400">Transport:</span>
            {(["stdio", "streamable-http"] as TransportMode[]).map((t) => (
              <button
                key={t}
                onClick={() => setTransport(t)}
                className={`px-2.5 py-1 rounded-md font-mono transition ${
                  transport === t
                    ? "bg-indigo-600 text-white"
                    : "text-slate-300 hover:bg-slate-800"
                }`}
              >
                {t}
              </button>
            ))}
          </div>

          {/* Model Input */}
          <div className="flex items-center gap-1.5 bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1">
            <span className="text-slate-400">Model:</span>
            <input
              value={model}
              onChange={(e) => setModel(e.target.value)}
              className="bg-transparent text-slate-100 font-mono w-24 focus:outline-none"
            />
          </div>

          {/* Resource Attachments */}
          <div className="flex items-center gap-1.5">
            <span className="text-slate-400">Attach:</span>
            {AVAILABLE_RESOURCES.map((uri) => {
              const active = attachedResources.includes(uri);
              return (
                <button
                  key={uri}
                  onClick={() => toggleResource(uri)}
                  className={`px-2 py-1 rounded-md font-mono border transition ${
                    active
                      ? "bg-teal-500/20 border-teal-500/40 text-teal-300"
                      : "bg-slate-900 border-slate-700 text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {uri.replace("risk://", "")}
                </button>
              );
            })}
          </div>
        </div>
      </header>

      {/* Main Split View */}
      <main className="flex-1 grid grid-cols-1 lg:grid-cols-12 min-h-0">
        {/* Left: AI Chat Window */}
        <section className="lg:col-span-7 flex flex-col border-r border-slate-800 min-h-0">
          <div className="flex-1 overflow-y-auto p-5 space-y-4">
            {messages.length === 0 && (
              <div className="max-w-xl mx-auto mt-8 space-y-5">
                <div className="text-center space-y-2">
                  <Sparkles className="w-8 h-8 text-indigo-400 mx-auto" />
                  <h2 className="text-lg font-semibold">Ask Your Local Risk Analyst</h2>
                  <p className="text-sm text-slate-400">
                    Every question triggers real MCP tool discovery, resource reads, and tool calls
                    against <code className="text-indigo-300">qwen3:8b</code>. Watch the live
                    protocol trace on the right.
                  </p>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {STARTER_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      onClick={() => sendMessage(prompt)}
                      className="text-left p-3 rounded-xl border border-slate-800 bg-slate-900/60 hover:bg-slate-900 hover:border-indigo-500/40 text-xs text-slate-300 transition"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((m, idx) => (
              <div
                key={idx}
                className={`flex gap-3 ${m.role === "user" ? "justify-end" : "justify-start"}`}
              >
                {m.role === "assistant" && (
                  <div className="w-8 h-8 rounded-lg bg-indigo-500/20 border border-indigo-500/30 flex items-center justify-center shrink-0 mt-0.5">
                    <Bot className="w-4 h-4 text-indigo-300" />
                  </div>
                )}
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                    m.role === "user"
                      ? "bg-indigo-600 text-white whitespace-pre-wrap"
                      : "bg-slate-900 border border-slate-800 text-slate-200"
                  }`}
                >
                  {m.role === "assistant" ? <MarkdownContent content={m.content} /> : m.content}
                </div>
                {m.role === "user" && (
                  <div className="w-8 h-8 rounded-lg bg-slate-800 flex items-center justify-center shrink-0 mt-0.5">
                    <User className="w-4 h-4 text-slate-300" />
                  </div>
                )}
              </div>
            ))}

            {pendingApproval && (
              <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 space-y-3">
                <div className="text-xs font-semibold text-amber-300 uppercase tracking-wider">
                  Human-in-the-Loop Approval Required (LangGraph Interrupt)
                </div>
                <p className="text-sm text-slate-200">{pendingApproval.message}</p>
                <pre className="text-xs font-mono bg-slate-950 border border-slate-800 rounded-lg p-2.5 text-slate-300 overflow-x-auto">
                  {JSON.stringify(pendingApproval.tool_calls, null, 2)}
                </pre>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => handleApproval(true)}
                    className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white"
                  >
                    Approve & Execute
                  </button>
                  <button
                    type="button"
                    onClick={() => handleApproval(false)}
                    className="px-3 py-1.5 rounded-lg bg-rose-600/80 hover:bg-rose-500 text-xs font-medium text-white"
                  >
                    Reject
                  </button>
                </div>
              </div>
            )}

            {isStreaming && (
              <div className="flex items-center gap-2 text-xs text-indigo-300 animate-pulse">
                <Activity className="w-4 h-4" />
                <span>Executing MCP + Ollama turn...</span>
              </div>
            )}
            <div ref={chatEndRef} />
          </div>

          {/* Chat Input */}
          <div className="border-t border-slate-800 p-4 bg-slate-900/40">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                sendMessage();
              }}
              className="flex items-center gap-2"
            >
              <input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Ask about batch runs, sub-steps, DoD deltas, or trade re-runs..."
                className="flex-1 bg-slate-900 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-500"
              />
              <button
                type="button"
                onClick={() => {
                  setMessages([]);
                  setTraces([]);
                  setThreadId(null);
                  setPendingApproval(null);
                }}
                title="Clear chat"
                className="p-2.5 rounded-xl border border-slate-700 text-slate-400 hover:text-slate-200 hover:bg-slate-800"
              >
                <Trash2 className="w-4 h-4" />
              </button>
              {isStreaming ? (
                <button
                  type="button"
                  onClick={stopStreaming}
                  className="px-4 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-500 text-sm font-medium flex items-center gap-2 transition"
                >
                  <Square className="w-3.5 h-3.5 fill-current" />
                  Stop
                </button>
              ) : (
                <button
                  type="submit"
                  disabled={!input.trim()}
                  className="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 text-sm font-medium flex items-center gap-2 transition"
                >
                  <Send className="w-4 h-4" />
                  Send
                </button>
              )}
            </form>
          </div>
        </section>

        {/* Right: MCP Learning Lab Inspector */}
        <section className="lg:col-span-5 flex flex-col bg-slate-900/30 min-h-0">
          {/* Tabs */}
          <div className="border-b border-slate-800 px-4 flex items-center gap-1">
            {[
              { id: "trace", label: `Live Trace (${traces.length})`, icon: Terminal },
              { id: "capabilities", label: "MCP Capabilities", icon: Wrench },
              { id: "data", label: "Risk Data", icon: Database },
            ].map((tab) => {
              const Icon = tab.icon;
              const active = rightTab === tab.id;
              return (
                <button
                  key={tab.id}
                  onClick={() => {
                    setRightTab(tab.id as typeof rightTab);
                    if (rightPaneRef.current) rightPaneRef.current.scrollTop = 0;
                  }}
                  className={`flex items-center gap-1.5 px-3 py-3 text-xs font-medium border-b-2 transition ${
                    active
                      ? "border-indigo-400 text-indigo-300"
                      : "border-transparent text-slate-400 hover:text-slate-200"
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  {tab.label}
                </button>
              );
            })}
          </div>

          <div ref={rightPaneRef} className="flex-1 overflow-y-auto p-4 space-y-3">
            {/* Tab 1: Live Trace */}
            {rightTab === "trace" && (
              <>
                {traces.length === 0 ? (
                  <p className="text-xs text-slate-500 text-center mt-10 leading-relaxed">
                    Send a message to observe live MCP protocol events (
                    <code className="text-slate-400">tools/list</code>,{" "}
                    <code className="text-slate-400">resource_read</code>,{" "}
                    <code className="text-slate-400">tools/call</code>, and LLM turns).
                  </p>
                ) : (
                  traces.map((tr) => (
                    <div
                      key={tr.id}
                      className="rounded-xl border border-slate-800 bg-slate-900/80 p-3 space-y-1.5"
                    >
                      <div className="flex items-center justify-between">
                        <TraceBadge type={tr.type} />
                        <span className="text-[11px] font-mono text-slate-400">
                          {tr.duration_ms} ms
                        </span>
                      </div>
                      <pre className="text-[11px] font-mono text-slate-300 overflow-x-auto whitespace-pre-wrap break-words">
                        {formatTracePayload(tr.payload)}
                      </pre>
                    </div>
                  ))
                )}
              </>
            )}

            {/* Tab 2: Capabilities */}
            {rightTab === "capabilities" && (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs text-slate-400">
                    Active transport: <code className="text-indigo-300">{transport}</code>
                  </span>
                  <button
                    onClick={() => loadCapabilities(transport)}
                    className="flex items-center gap-1 text-xs text-indigo-300 hover:underline"
                  >
                    <RefreshCw className="w-3 h-3" /> Refresh
                  </button>
                </div>

                {capError && (
                  <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">
                    {capError}
                  </div>
                )}

                {capabilities && (
                  <>
                    {capabilities.servers && capabilities.servers.length > 0 && (
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-[11px] text-slate-400">Servers:</span>
                        {capabilities.servers.map((srv) => (
                          <span
                            key={srv}
                            className="px-2 py-0.5 rounded bg-indigo-500/15 border border-indigo-500/30 font-mono text-[11px] text-indigo-300"
                          >
                            {srv}
                          </span>
                        ))}
                      </div>
                    )}
                    <div>
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2 flex items-center gap-1.5">
                        <Wrench className="w-3.5 h-3.5" /> Tools ({capabilities.tools.length})
                      </h3>
                      <div className="space-y-2">
                        {capabilities.tools.map((t) => (
                          <div
                            key={t.name}
                            className="p-2.5 rounded-lg border border-slate-800 bg-slate-900/70"
                          >
                            <div className="font-mono text-xs text-indigo-300">{t.name}</div>
                            <div className="text-xs text-slate-400 mt-0.5">{t.description}</div>
                          </div>
                        ))}
                      </div>
                    </div>

                    <div>
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2 flex items-center gap-1.5">
                        <FileText className="w-3.5 h-3.5" /> Resources (
                        {capabilities.resources.length + capabilities.resource_templates.length})
                      </h3>
                      <div className="space-y-2">
                        {capabilities.resources.map((r) => (
                          <div
                            key={r.uri}
                            className="p-2.5 rounded-lg border border-slate-800 bg-slate-900/70 flex items-center justify-between gap-2"
                          >
                            <div>
                              <div className="font-mono text-xs text-teal-300">{r.uri}</div>
                              <div className="text-xs text-slate-400">{r.description}</div>
                            </div>
                            <button
                              onClick={() => inspectResource(r.uri)}
                              className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-xs shrink-0"
                            >
                              Read
                            </button>
                          </div>
                        ))}
                        {capabilities.resource_templates.map((rt) => (
                          <div
                            key={rt.uri_template}
                            className="p-2.5 rounded-lg border border-slate-800 bg-slate-900/70"
                          >
                            <div className="font-mono text-xs text-teal-300">
                              {rt.uri_template}
                            </div>
                            <div className="text-xs text-slate-400">{rt.description}</div>
                          </div>
                        ))}
                      </div>
                      {resourcePreview && (
                        <div className="mt-2 p-3 rounded-lg border border-teal-500/30 bg-slate-950 text-xs">
                          <div className="font-mono text-teal-300 mb-2">
                            {resourcePreview.uri}
                          </div>
                          <MarkdownContent content={resourcePreview.content} />
                        </div>
                      )}
                    </div>

                    <div>
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2 flex items-center gap-1.5">
                        <Layers className="w-3.5 h-3.5" /> Prompts ({capabilities.prompts.length})
                      </h3>
                      <div className="space-y-2">
                        {capabilities.prompts.map((p) => (
                          <div
                            key={p.name}
                            className="p-2.5 rounded-lg border border-slate-800 bg-slate-900/70"
                          >
                            <div className="font-mono text-xs text-amber-300">{p.name}</div>
                            <div className="text-xs text-slate-400">{p.description}</div>
                          </div>
                        ))}
                      </div>
                    </div>
                  </>
                )}
              </div>
            )}

            {/* Tab 3: Ground Truth Risk Data */}
            {rightTab === "data" && (
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs text-slate-400">
                    Business Date:{" "}
                    <code className="text-slate-200">{summary?.business_date ?? "..."}</code>
                  </span>
                  <button
                    onClick={loadSummary}
                    className="flex items-center gap-1 text-xs text-indigo-300 hover:underline"
                  >
                    <RefreshCw className="w-3 h-3" /> Refresh
                  </button>
                </div>
                {summary?.runs.map((run) => {
                  const isOpen = expandedRunId === run.batch_run_id;
                  const steps = expandedSteps[run.batch_run_id] ?? [];
                  return (
                    <div
                      key={run.batch_run_id}
                      className="rounded-xl border border-slate-800 bg-slate-900/70 overflow-hidden"
                    >
                      <button
                        type="button"
                        onClick={() => toggleRunSteps(run)}
                        className="w-full text-left p-3 space-y-1.5 hover:bg-slate-900 transition"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-xs text-slate-200 flex items-center gap-1.5">
                            {isOpen ? (
                              <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
                            ) : (
                              <ChevronRight className="w-3.5 h-3.5 text-slate-400" />
                            )}
                            {run.batch_name}
                          </span>
                          <StatusBadge status={run.status} />
                        </div>
                        <div className="text-[11px] font-mono text-slate-400 pl-5">
                          {run.batch_run_id} (R{run.run_version})
                        </div>
                        <div className="flex items-center gap-3 text-xs text-slate-300 pl-5">
                          <span>Duration: {run.duration_sec}s</span>
                          <span className="text-emerald-300">OK: {run.success_trades}</span>
                          <span className="text-rose-300">Fail: {run.failed_trades}</span>
                          <span className="text-purple-300">Stuck: {run.stuck_trades}</span>
                        </div>
                        {run.failure_reason && (
                          <div className="text-[11px] text-amber-300/90 pl-5">{run.failure_reason}</div>
                        )}
                      </button>
                      {isOpen && (
                        <div className="border-t border-slate-800 bg-slate-950/70 px-3 py-2.5 space-y-1.5">
                          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                            6-Step Workflow Pipeline
                          </div>
                          {steps.map((s) => (
                            <div
                              key={s.step_id}
                              className="flex items-center justify-between text-xs py-1 border-b border-slate-900 last:border-0"
                            >
                              <div className="flex items-center gap-2">
                                <span className="font-mono text-slate-500">{s.step_order}.</span>
                                <span className="font-mono text-slate-200">{s.step_name}</span>
                              </div>
                              <div className="flex items-center gap-2">
                                <span className="text-[11px] text-slate-400">{s.duration_sec}s</span>
                                <StatusBadge status={s.status} />
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </section>
      </main>
    </div>
  );
}
