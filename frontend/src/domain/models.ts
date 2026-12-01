export interface User {
  id: string;
  email: string;
  username: string;
  is_active: boolean;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface LoginInput {
  identifier: string;
  password: string;
}

export interface RegisterInput {
  email: string;
  username: string;
  password: string;
}

export type AgentExecutionMode = "react" | "autonomous";

export interface Agent {
  id: string;
  name: string;
  description: string;
  system_prompt: string;
  model_name: string;
  auto_fallback: boolean;
  temperature: number;
  tools: string[];
  execution_mode: AgentExecutionMode;
  max_steps: number;
  require_approval: boolean;
  created_at: string;
  updated_at: string;
}

export interface AgentCreateInput {
  name: string;
  description: string;
  system_prompt: string;
  model_name: string;
  auto_fallback: boolean;
  temperature: number;
  tools: string[];
  execution_mode: AgentExecutionMode;
  max_steps: number;
  require_approval: boolean;
}

export type AgentUpdateInput = Partial<AgentCreateInput>;

export interface AgentTemplate {
  id: string;
  name: string;
  description: string;
  system_prompt: string;
  model_name: string;
  auto_fallback: boolean;
  temperature: number;
  tools: string[];
  execution_mode: AgentExecutionMode;
  max_steps: number;
  require_approval: boolean;
  sample_prompts: string[];
}

export interface KeySlotStatus {
  alias: string;
  active: boolean;
  cooldown_remaining_seconds: number;
  total_requests: number;
  rate_limit_hits: number;
}

export interface PoolOverview {
  total_keys: number;
  available_models: string[];
  available_tools: string[];
  keys: KeySlotStatus[];
}

export interface ToolMetadata {
  name: string;
  description: string;
}

export interface ExecutionLog {
  id: string;
  agent_id: string;
  session_id: string | null;
  key_alias: string;
  model_name: string;
  status: "success" | "rate_limited" | "error";
  latency_ms: number;
  tools_called: string[];
  error_message: string | null;
  created_at: string;
}

export interface ConversationSession {
  id: string;
  agent_id: string;
  title: string;
  created_at: string;
}

export interface AutonomousPlanState {
  steps: string[];
  current_step: number;
  completed_steps: number;
  status: "planned" | "running" | "awaiting_approval" | "synthesizing" | "done" | "cancelled";
}

export interface PendingInterrupt {
  question: string;
  goal?: string;
  steps_completed?: number;
  total_steps?: number;
  summary?: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "tool";
  content: string;
  tool_name?: string | null;
  tool_args?: Record<string, unknown> | null;
  tool_status?: "running" | "done" | "error";
  duration_ms?: number;
  model_used?: string | null;
  key_alias?: string | null;
}

export interface StreamEvent {
  type: "session" | "meta" | "token" | "tool_start" | "tool_end" | "plan" | "interrupt" | "done" | "error";
  session_id?: string;
  content?: string;
  tool_name?: string | null;
  model_used?: string | null;
  key_alias?: string | null;
}
