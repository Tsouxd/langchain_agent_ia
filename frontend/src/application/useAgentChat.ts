import { useCallback, useEffect, useRef, useState } from "react";
import type {
  AutonomousPlanState,
  ChatMessage,
  ConversationSession,
  PendingInterrupt,
  StreamEvent,
} from "../domain/models";
import { apiClient } from "../infrastructure/apiClient";

function parseToolArgs(raw: string | undefined): Record<string, unknown> | null {
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw);
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      return parsed as Record<string, unknown>;
    }
  } catch {
    /* ignore malformed tool args */
  }
  return null;
}

function parseJsonPayload<T>(raw: string | undefined): T | null {
  if (!raw) return null;
  try {
    return JSON.parse(raw) as T;
  } catch {
    return null;
  }
}

function describeRunningTool(toolName: string | null | undefined, args: Record<string, unknown> | null): string {
  const url = typeof args?.url === "string" ? args.url : typeof args?.start_url === "string" ? args.start_url : null;
  if (toolName === "web_scrape" && url) {
    try {
      return `Lecture de ${new URL(url).hostname}...`;
    } catch {
      return "Scraping de la page...";
    }
  }
  if (toolName === "web_crawl" && url) {
    try {
      return `Exploration de ${new URL(url).hostname}...`;
    } catch {
      return "Exploration du site...";
    }
  }
  if (toolName === "calculator") return "Calcul en cours...";
  if (toolName === "current_datetime") return "Vérification de la date...";
  return `Exécution de ${toolName ?? "l'outil"}...`;
}

function isToolErrorOutput(content: string): boolean {
  return (
    content.startsWith("Scraping error:") ||
    content.startsWith("Crawl error:") ||
    content.startsWith("Calculation error:") ||
    content.startsWith("Tool error") ||
    content.startsWith("Unknown tool:")
  );
}

function isAbortError(err: unknown): boolean {
  return (
    (err instanceof DOMException && err.name === "AbortError") ||
    (err instanceof Error && err.name === "AbortError")
  );
}

export function useAgentChat(agentId: string | null) {
  const [sessions, setSessions] = useState<ConversationSession[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [isStreaming, setIsStreaming] = useState(false);
  const [activityStatus, setActivityStatus] = useState<string | null>(null);
  const [planState, setPlanState] = useState<AutonomousPlanState | null>(null);
  const [pendingInterrupt, setPendingInterrupt] = useState<PendingInterrupt | null>(null);
  const [error, setError] = useState<string | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  const stopStreaming = useCallback(() => {
    abortControllerRef.current?.abort();
  }, []);

  const loadSessions = useCallback(async () => {
    if (!agentId) {
      setSessions([]);
      return;
    }
    try {
      const data = await apiClient.listSessions(agentId);
      setSessions(data);
    } catch {
      setSessions([]);
    }
  }, [agentId]);

  useEffect(() => {
    abortControllerRef.current?.abort();
    setMessages([]);
    setSessionId(null);
    setActivityStatus(null);
    setPlanState(null);
    setPendingInterrupt(null);
    setError(null);
    void loadSessions();
    return () => {
      abortControllerRef.current?.abort();
    };
  }, [agentId, loadSessions]);

  const resetChat = useCallback(() => {
    abortControllerRef.current?.abort();
    setMessages([]);
    setSessionId(null);
    setActivityStatus(null);
    setPlanState(null);
    setPendingInterrupt(null);
    setError(null);
  }, []);

  const selectSession = useCallback(async (targetSessionId: string) => {
    abortControllerRef.current?.abort();
    setError(null);
    setActivityStatus(null);
    setPlanState(null);
    setPendingInterrupt(null);
    setSessionId(targetSessionId);
    try {
      const history = await apiClient.listMessages(targetSessionId);
      setMessages(
        history.map((m) =>
          m.role === "tool"
            ? {
                ...m,
                tool_status: isToolErrorOutput(m.content) ? "error" : "done",
              }
            : m
        )
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load session history");
    }
  }, []);

  const renameSession = useCallback(async (targetSessionId: string, title: string) => {
    const updated = await apiClient.renameSession(targetSessionId, title);
    setSessions((prev) => prev.map((s) => (s.id === targetSessionId ? updated : s)));
  }, []);

  const deleteSession = useCallback(
    async (targetSessionId: string) => {
      await apiClient.deleteSession(targetSessionId);
      setSessions((prev) => prev.filter((s) => s.id !== targetSessionId));
      if (sessionId === targetSessionId) {
        resetChat();
      }
    },
    [resetChat, sessionId]
  );

  const consumeStream = useCallback(
    async (
      streamFactory: (signal: AbortSignal) => AsyncGenerator<StreamEvent>,
      initialMessages: ChatMessage[],
      assistantId: string
    ) => {
      const controller = new AbortController();
      abortControllerRef.current = controller;

      setError(null);
      setIsStreaming(true);
      setPendingInterrupt(null);
      setActivityStatus("Réflexion en cours...");
      const runningQueue: Array<{ id: string; toolName: string | null | undefined; startedAt: number }> = [];

      setMessages(initialMessages);
      let wasAborted = false;

      try {
        for await (const event of streamFactory(controller.signal)) {
          if (controller.signal.aborted) {
            wasAborted = true;
            break;
          }
          if (event.type === "session" && event.session_id) {
            setSessionId(event.session_id);
          } else if (event.type === "meta") {
            setActivityStatus(`Réflexion (${event.model_used ?? "Gemini"})...`);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? { ...m, model_used: event.model_used, key_alias: event.key_alias }
                  : m
              )
            );
          } else if (event.type === "plan") {
            const parsedPlan = parseJsonPayload<AutonomousPlanState>(event.content);
            if (parsedPlan) {
              setPlanState(parsedPlan);
              if (parsedPlan.status === "planned") {
                setActivityStatus(`Plan autonome créé (${parsedPlan.steps.length} étapes)...`);
              } else if (parsedPlan.status === "running") {
                setActivityStatus(
                  `Étape ${parsedPlan.current_step + 1}/${parsedPlan.steps.length} en cours...`
                );
              } else if (parsedPlan.status === "awaiting_approval") {
                setActivityStatus("En attente de validation humaine...");
              } else if (parsedPlan.status === "synthesizing") {
                setActivityStatus("Synthèse du rapport final...");
              }
            }
          } else if (event.type === "interrupt") {
            const interruptData = parseJsonPayload<PendingInterrupt>(event.content);
            if (interruptData) {
              setPendingInterrupt(interruptData);
              setActivityStatus("Validation requise pour continuer");
            }
          } else if (event.type === "tool_start") {
            const parsedArgs = parseToolArgs(event.content);
            const toolId = crypto.randomUUID();
            runningQueue.push({
              id: toolId,
              toolName: event.tool_name,
              startedAt: performance.now(),
            });
            setActivityStatus(describeRunningTool(event.tool_name, parsedArgs));

            const toolMessage: ChatMessage = {
              id: toolId,
              role: "tool",
              tool_name: event.tool_name,
              tool_args: parsedArgs,
              tool_status: "running",
              content: "",
              model_used: event.model_used,
              key_alias: event.key_alias,
            };

            setMessages((prev) => {
              const idx = prev.findIndex((m) => m.id === assistantId);
              if (idx === -1) return [...prev, toolMessage];
              const next = [...prev];
              next.splice(idx, 0, toolMessage);
              return next;
            });
          } else if (event.type === "tool_end") {
            const matchIdx = runningQueue.findIndex((item) => item.toolName === event.tool_name);
            const entry = matchIdx >= 0 ? runningQueue.splice(matchIdx, 1)[0] : runningQueue.shift();
            const resultText = event.content ?? "";
            const status: "done" | "error" = isToolErrorOutput(resultText) ? "error" : "done";
            setActivityStatus("Synthèse des résultats...");

            if (entry) {
              const durationMs = Math.max(1, Math.round(performance.now() - entry.startedAt));
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === entry.id
                    ? {
                        ...m,
                        tool_status: status,
                        duration_ms: durationMs,
                        content: resultText,
                      }
                    : m
                )
              );
            } else {
              setMessages((prev) => [
                ...prev,
                {
                  id: crypto.randomUUID(),
                  role: "tool",
                  tool_name: event.tool_name,
                  tool_status: status,
                  content: resultText,
                },
              ]);
            }
          } else if (event.type === "token" && event.content) {
            setActivityStatus("Rédaction de la réponse...");
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? {
                      ...m,
                      content: m.content + event.content,
                      model_used: event.model_used,
                      key_alias: event.key_alias,
                    }
                  : m
              )
            );
          } else if (event.type === "error") {
            setError(event.content || "Agent execution failed.");
          }
        }
        if (controller.signal.aborted) {
          wasAborted = true;
        }
      } catch (err) {
        if (isAbortError(err) || controller.signal.aborted) {
          wasAborted = true;
        } else {
          setError(err instanceof Error ? err.message : "Streaming error");
        }
      } finally {
        if (abortControllerRef.current === controller) {
          abortControllerRef.current = null;
        }

        const stoppedIds = new Set(runningQueue.map((item) => item.id));
        setMessages((prev) =>
          prev
            .map((m) => {
              if (wasAborted && stoppedIds.has(m.id)) {
                return {
                  ...m,
                  tool_status: "error" as const,
                  content: m.content || "Analyse interrompue par l'utilisateur.",
                };
              }
              if (wasAborted && m.id === assistantId && m.content.trim() !== "") {
                return {
                  ...m,
                  content: `${m.content.trimEnd()}\n\n*[Analyse interrompue]*`,
                };
              }
              return m;
            })
            .filter((m) => !(m.id === assistantId && m.content.trim() === ""))
        );
        setActivityStatus(null);
        setIsStreaming(false);
        void loadSessions();
      }
    },
    [loadSessions]
  );

  const sendMessage = useCallback(
    async (targetAgentId: string, text: string) => {
      const trimmed = text.trim();
      if (!trimmed || isStreaming) return;

      setPlanState(null);
      const userId = crypto.randomUUID();
      const assistantId = crypto.randomUUID();
      const nextMessages: ChatMessage[] = [
        ...messages,
        { id: userId, role: "user", content: trimmed },
        { id: assistantId, role: "assistant", content: "" },
      ];

      await consumeStream(
        (signal) => apiClient.streamChat(targetAgentId, trimmed, sessionId, signal),
        nextMessages,
        assistantId
      );
    },
    [consumeStream, isStreaming, messages, sessionId]
  );

  const resumeExecution = useCallback(
    async (targetAgentId: string, approved: boolean, feedback = "") => {
      if (!sessionId || isStreaming) return;

      const userId = crypto.randomUUID();
      const assistantId = crypto.randomUUID();
      const label = approved ? "Validation accordée" : "Validation refusée";
      const suffix = feedback.trim() ? ` (${feedback.trim()})` : "";
      const nextMessages: ChatMessage[] = [
        ...messages,
        { id: userId, role: "user", content: `[${label}${suffix}]` },
        { id: assistantId, role: "assistant", content: "" },
      ];

      await consumeStream(
        (signal) => apiClient.streamResume(targetAgentId, sessionId, approved, feedback, signal),
        nextMessages,
        assistantId
      );
    },
    [consumeStream, isStreaming, messages, sessionId]
  );

  return {
    sessions,
    messages,
    sessionId,
    isStreaming,
    activityStatus,
    planState,
    pendingInterrupt,
    error,
    sendMessage,
    resumeExecution,
    stopStreaming,
    resetChat,
    selectSession,
    renameSession,
    deleteSession,
  };
}
