export type TransportMode = "stdio" | "streamable-http";
export type OrchestratorMode = "raw" | "langgraph" | "deepagent";

export interface PendingApproval {
  thread_id: string;
  message: string;
  tool_calls: { name: string; args: Record<string, unknown> }[];
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

export interface TraceEvent {
  id: string;
  type:
    | "mcp_connect"
    | "tools_list"
    | "resource_read"
    | "skill_loaded"
    | "knowledge_hit"
    | "graph_node"
    | "llm_request"
    | "llm_response"
    | "mcp_tool_call"
    | "mcp_tool_result";
  duration_ms: number;
  payload: Record<string, unknown>;
}

export interface McpCapabilities {
  transport: string;
  servers?: string[];
  tools: { name: string; description?: string; input_schema?: unknown }[];
  resources: { uri: string; name: string; description?: string }[];
  resource_templates: { uri_template: string; name: string; description?: string }[];
  prompts: {
    name: string;
    description?: string;
    arguments: { name: string; description?: string; required?: boolean }[];
  }[];
}

export interface BatchStep {
  step_id: string;
  step_order: number;
  step_name: string;
  status: string;
  duration_sec: number;
  trades_processed: number;
  trades_failed: number;
  error_code?: string | null;
  error_message?: string | null;
}

export interface BatchRunSummary {
  batch_run_id: string;
  batch_name: string;
  business_date: string;
  run_version: number;
  status: string;
  duration_sec: number;
  total_trades: number;
  success_trades: number;
  failed_trades: number;
  stuck_trades: number;
  failure_reason?: string | null;
}

export interface DailySummary {
  business_date: string;
  total_runs: number;
  completed_runs: number;
  partial_success_runs: number;
  failed_runs: number;
  stuck_runs: number;
  total_trades: number;
  success_trades: number;
  failed_trades: number;
  stuck_trades: number;
  runs: BatchRunSummary[];
}
