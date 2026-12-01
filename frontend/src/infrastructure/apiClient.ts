import type {
  Agent,
  AgentCreateInput,
  AgentTemplate,
  AgentUpdateInput,
  AuthResponse,
  ChatMessage,
  ConversationSession,
  ExecutionLog,
  LoginInput,
  PoolOverview,
  RegisterInput,
  StreamEvent,
  ToolMetadata,
  User,
} from "../domain/models";

const TOKEN_STORAGE_KEY = "auth_token";
let unauthorizedListener: (() => void) | null = null;

export function getAuthToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setAuthToken(token: string | null): void {
  try {
    if (token) {
      localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    /* stockage indisponible */
  }
}

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedListener = handler;
}

function buildHeaders(extra?: HeadersInit, skipAuth = false): HeadersInit {
  const token = skipAuth ? null : getAuthToken();
  return {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...extra,
  };
}

async function requestJson<T>(
  url: string,
  init?: RequestInit,
  options?: { skipAuth?: boolean; suppressUnauthorizedEvent?: boolean }
): Promise<T> {
  const response = await fetch(url, {
    ...init,
    headers: buildHeaders(init?.headers, options?.skipAuth),
  });
  if (!response.ok) {
    if (response.status === 401 && !options?.suppressUnauthorizedEvent) {
      setAuthToken(null);
      unauthorizedListener?.();
    }
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `HTTP ${response.status}`);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return response.json() as Promise<T>;
}

async function* readSseResponse(
  response: Response,
  signal?: AbortSignal
): AsyncGenerator<StreamEvent> {
  if (!response.ok || !response.body) {
    if (response.status === 401) {
      setAuthToken(null);
      unauthorizedListener?.();
    }
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Chat stream failed (${response.status})`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  const onAbort = () => {
    void reader.cancel().catch(() => {});
  };
  signal?.addEventListener("abort", onAbort, { once: true });

  try {
    while (true) {
      if (signal?.aborted) break;
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const lines = buffer.split("\n\n");
      buffer = lines.pop() ?? "";

      for (const chunk of lines) {
        const line = chunk.trim();
        if (!line.startsWith("data:")) continue;
        const jsonStr = line.slice(5).trim();
        if (jsonStr) {
          yield JSON.parse(jsonStr) as StreamEvent;
        }
      }
    }
  } finally {
    signal?.removeEventListener("abort", onAbort);
  }
}

export const apiClient = {
  register: (payload: RegisterInput): Promise<AuthResponse> =>
    requestJson<AuthResponse>(
      "/api/auth/register",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      { skipAuth: true, suppressUnauthorizedEvent: true }
    ),

  login: (payload: LoginInput): Promise<AuthResponse> =>
    requestJson<AuthResponse>(
      "/api/auth/login",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      { skipAuth: true, suppressUnauthorizedEvent: true }
    ),

  me: (): Promise<User> => requestJson<User>("/api/auth/me"),

  logout: (): Promise<{ detail: string }> =>
    requestJson<{ detail: string }>(
      "/api/auth/logout",
      { method: "POST" },
      { suppressUnauthorizedEvent: true }
    ),

  listAgents: (): Promise<Agent[]> => requestJson<Agent[]>("/api/agents"),

  listAgentTemplates: (): Promise<AgentTemplate[]> =>
    requestJson<AgentTemplate[]>("/api/agents/templates"),

  createAgentFromTemplate: (templateId: string, name?: string): Promise<Agent> =>
    requestJson<Agent>(`/api/agents/from-template/${encodeURIComponent(templateId)}`, {
      method: "POST",
      ...(name ? { body: JSON.stringify({ name }) } : {}),
    }),

  createAgent: (payload: AgentCreateInput): Promise<Agent> =>
    requestJson<Agent>("/api/agents", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateAgent: (agentId: string, payload: AgentUpdateInput): Promise<Agent> =>
    requestJson<Agent>(`/api/agents/${agentId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteAgent: (agentId: string): Promise<void> =>
    requestJson<void>(`/api/agents/${agentId}`, { method: "DELETE" }),

  listSessions: (agentId: string): Promise<ConversationSession[]> =>
    requestJson<ConversationSession[]>(`/api/agents/${agentId}/sessions`),

  listMessages: (sessionId: string): Promise<ChatMessage[]> =>
    requestJson<ChatMessage[]>(`/api/agents/sessions/${sessionId}/messages`),

  renameSession: (sessionId: string, title: string): Promise<ConversationSession> =>
    requestJson<ConversationSession>(`/api/agents/sessions/${sessionId}`, {
      method: "PATCH",
      body: JSON.stringify({ title }),
    }),

  deleteSession: (sessionId: string): Promise<void> =>
    requestJson<void>(`/api/agents/sessions/${sessionId}`, { method: "DELETE" }),

  getPoolStatus: (): Promise<PoolOverview> => requestJson<PoolOverview>("/api/pool/status"),

  getToolsMetadata: (): Promise<ToolMetadata[]> => requestJson<ToolMetadata[]>("/api/pool/tools"),

  listExecutionLogs: (agentId?: string): Promise<ExecutionLog[]> => {
    const query = agentId ? `?agent_id=${encodeURIComponent(agentId)}` : "";
    return requestJson<ExecutionLog[]>(`/api/pool/logs${query}`);
  },

  async *streamChat(
    agentId: string,
    message: string,
    sessionId: string | null,
    signal?: AbortSignal
  ): AsyncGenerator<StreamEvent> {
    const response = await fetch(`/api/agents/${agentId}/chat`, {
      method: "POST",
      headers: buildHeaders(),
      body: JSON.stringify({ message, session_id: sessionId }),
      signal,
    });
    yield* readSseResponse(response, signal);
  },

  async *streamResume(
    agentId: string,
    sessionId: string,
    approved: boolean,
    feedback: string,
    signal?: AbortSignal
  ): AsyncGenerator<StreamEvent> {
    const response = await fetch(`/api/agents/${agentId}/chat/resume`, {
      method: "POST",
      headers: buildHeaders(),
      body: JSON.stringify({ session_id: sessionId, approved, feedback }),
      signal,
    });
    yield* readSseResponse(response, signal);
  },
};
