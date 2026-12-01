import { FormEvent, Suspense, lazy, useEffect, useRef, useState } from "react";
import {
  Bot,
  Check,
  CheckCircle2,
  Circle,
  Globe,
  Loader2,
  Pencil,
  Plus,
  ShieldAlert,
  Sparkles,
  Square,
  Trash2,
  X,
} from "lucide-react";
import type {
  Agent,
  AgentTemplate,
  AutonomousPlanState,
  ChatMessage,
  ConversationSession,
  PendingInterrupt,
} from "../../domain/models";
import { Markdown } from "./Markdown";
import { ToolActivityCard } from "./ToolActivityCard";

const AgentRobot = lazy(() => import("./AgentRobot").then((m) => ({ default: m.AgentRobot })));

const DEFAULT_SCRAPER_PROMPTS = [
  "Scrape https://books.toscrape.com/ et liste les livres affichés (titre, prix, disponibilité) dans un tableau Markdown.",
  "Explore https://quotes.toscrape.com/ avec web_crawl (max 3 pages) et résume les citations et auteurs.",
  "Analyse https://news.ycombinator.com/ et extrais les 10 premiers titres avec leurs URLs.",
];

const DEFAULT_AUTONOMOUS_PROMPTS = [
  "Fais une veille autonome sur https://books.toscrape.com/ : identifie les livres visibles sous 20£ et prépare un rapport comparatif.",
  "Explore https://quotes.toscrape.com/ en plusieurs étapes et dresse une synthèse des citations et auteurs principaux.",
];

interface ChatPlaygroundProps {
  agent: Agent | null;
  templates?: AgentTemplate[];
  sessions: ConversationSession[];
  activeSessionId: string | null;
  messages: ChatMessage[];
  isStreaming: boolean;
  activityStatus?: string | null;
  planState?: AutonomousPlanState | null;
  pendingInterrupt?: PendingInterrupt | null;
  error: string | null;
  onSend: (agentId: string, text: string) => Promise<void>;
  onResume: (agentId: string, approved: boolean, feedback?: string) => Promise<void>;
  onStop: () => void;
  onReset: () => void;
  onSelectSession: (sessionId: string) => Promise<void>;
  onRenameSession: (sessionId: string, title: string) => Promise<void>;
  onDeleteSession: (sessionId: string) => Promise<void>;
  onEditAgent: () => void;
  onQuickCreateTemplate?: (templateId: string) => Promise<unknown>;
  onOpenStudio?: () => void;
}

export function ChatPlayground({
  agent,
  templates = [],
  sessions,
  activeSessionId,
  messages,
  isStreaming,
  activityStatus,
  planState,
  pendingInterrupt,
  error,
  onSend,
  onResume,
  onStop,
  onReset,
  onSelectSession,
  onRenameSession,
  onDeleteSession,
  onEditAgent,
  onQuickCreateTemplate,
  onOpenStudio,
}: ChatPlaygroundProps) {
  const [input, setInput] = useState("");
  const [approvalFeedback, setApprovalFeedback] = useState("");
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameTitle, setRenameTitle] = useState("");
  const [creatingTemplateId, setCreatingTemplateId] = useState<string | null>(null);
  const [createError, setCreateError] = useState<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: isStreaming ? "auto" : "smooth", block: "end" });
  }, [messages, isStreaming, planState, pendingInterrupt]);

  const handleQuickCreate = async (templateId: string) => {
    if (!onQuickCreateTemplate) return;
    setCreateError(null);
    setCreatingTemplateId(templateId);
    try {
      await onQuickCreateTemplate(templateId);
    } catch (err) {
      setCreateError(err instanceof Error ? err.message : "Erreur lors de la création");
    } finally {
      setCreatingTemplateId(null);
    }
  };

  if (!agent) {
    return (
      <div className="card empty-playground">
        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 8 }}>
          <Globe size={20} />
          <h3>Aucun agent sélectionné</h3>
        </div>
        <p className="muted" style={{ marginTop: 0 }}>
          Créez un agent en 1 clic pour tester le scraping ou le mode autonome dans l'application,
          ou configurez votre propre agent dans le Studio.
        </p>
        {createError && <p className="error">{createError}</p>}
        <div className="template-actions" style={{ marginTop: 14 }}>
          {onQuickCreateTemplate && (
            <>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => void handleQuickCreate("autonomous-scraper")}
                disabled={creatingTemplateId !== null}
              >
                <Bot size={15} />
                {creatingTemplateId === "autonomous-scraper"
                  ? "Création..."
                  : "Créer l'agent Autonome"}
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => void handleQuickCreate("web-scraper")}
                disabled={creatingTemplateId !== null}
              >
                <Globe size={15} />
                {creatingTemplateId === "web-scraper"
                  ? "Création..."
                  : "Créer le Scraper Web"}
              </button>
            </>
          )}
          {onOpenStudio && (
            <button type="button" className="btn" onClick={onOpenStudio}>
              <Plus size={15} /> Studio
            </button>
          )}
        </div>
      </div>
    );
  }

  const isAutonomous = agent.execution_mode === "autonomous";
  const hasScraperTool =
    agent.tools.includes("web_scrape") || agent.tools.includes("web_crawl");
  const matchedTemplate = templates.find(
    (t) =>
      t.name === agent.name ||
      (t.execution_mode === agent.execution_mode &&
        t.tools.some((tool) => agent.tools.includes(tool)))
  );
  const starterPrompts = isAutonomous
    ? (matchedTemplate?.sample_prompts ?? DEFAULT_AUTONOMOUS_PROMPTS)
    : hasScraperTool
      ? (matchedTemplate?.sample_prompts ?? DEFAULT_SCRAPER_PROMPTS)
      : [];

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (isStreaming || pendingInterrupt || !input.trim()) return;
    const text = input;
    setInput("");
    await onSend(agent.id, text);
  };

  const handleDecision = async (approved: boolean) => {
    const note = approvalFeedback;
    setApprovalFeedback("");
    await onResume(agent.id, approved, note);
  };

  const handlePickStarter = (prompt: string) => {
    setInput(prompt);
    inputRef.current?.focus();
  };

  const handleRenameSubmit = async (sessionId: string) => {
    if (renameTitle.trim()) {
      await onRenameSession(sessionId, renameTitle.trim());
    }
    setRenamingId(null);
  };

  return (
    <div className="chat-box">
      <div className="chat-head">
        <div className="chat-id">
          <Suspense fallback={<span className="orb" style={{ width: 44, height: 44 }} />}>
            <AgentRobot size={44} active={isStreaming} />
          </Suspense>
          <h2>{agent.name}</h2>
          <span className="badge">{agent.model_name}</span>
          {isAutonomous && (
            <span className="badge ok">Autonome · {agent.max_steps} étapes</span>
          )}
          <span className="muted" title={agent.tools.join(", ")}>
            {agent.tools.length} outils
          </span>
        </div>
        <div className="sessions">
          <button className="btn btn-sm" onClick={onEditAgent} disabled={isStreaming}>
            <Pencil size={14} /> Éditer
          </button>
          <button className="btn btn-sm" onClick={onReset} disabled={isStreaming}>
            Nouvelle session
          </button>
        </div>
      </div>

      {sessions.length > 0 && (
        <div className="sessions">
          <span className="muted">Sessions</span>
          {sessions.map((session) => (
            <div key={session.id} className="session">
              {renamingId === session.id ? (
                <input
                  className="input input-sm"
                  value={renameTitle}
                  onChange={(e) => setRenameTitle(e.target.value)}
                  onBlur={() => void handleRenameSubmit(session.id)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") void handleRenameSubmit(session.id);
                    if (e.key === "Escape") setRenamingId(null);
                  }}
                  autoFocus
                />
              ) : (
                <button
                  className={`btn btn-sm ${activeSessionId === session.id ? "btn-primary" : ""}`}
                  onClick={() => void onSelectSession(session.id)}
                  disabled={isStreaming}
                >
                  {session.title}
                </button>
              )}
              <button
                className="btn icon-btn"
                title="Renommer"
                aria-label="Renommer la session"
                onClick={() => {
                  setRenamingId(session.id);
                  setRenameTitle(session.title);
                }}
              >
                <Pencil size={12} />
              </button>
              <button
                className="btn btn-danger icon-btn"
                title="Supprimer la session"
                aria-label="Supprimer la session"
                onClick={() => void onDeleteSession(session.id)}
              >
                <Trash2 size={12} />
              </button>
            </div>
          ))}
        </div>
      )}

      {error && <div className="error">{error}</div>}

      <div className="chat-messages">
        {messages.length === 0 && (
          <div className="chat-empty">
            <Suspense fallback={<span className="orb" style={{ width: 260, height: 260 }} />}>
              <AgentRobot size={260} active={isStreaming} />
            </Suspense>
            <h3>{agent.name}</h3>
            <p className="muted">
              {agent.description || "Posez une question pour démarrer la conversation."}
            </p>
            {starterPrompts.length > 0 && (
              <div className="prompt-chips">
                {starterPrompts.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    className="prompt-chip"
                    onClick={() => handlePickStarter(prompt)}
                  >
                    {isAutonomous ? <Bot size={13} /> : <Globe size={13} />}
                    <span>{prompt}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {planState && planState.steps.length > 0 && (
          <div className="plan-card">
            <div className="plan-head">
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <Bot size={15} />
                <strong>Plan autonome LangGraph</strong>
              </div>
              <span className="mono muted">
                {Math.min(planState.completed_steps, planState.steps.length)}/{planState.steps.length}
              </span>
            </div>
            <ul className="plan-steps">
              {planState.steps.map((step, idx) => {
                const isDone =
                  planState.status === "done" || idx < planState.completed_steps;
                const isRunning =
                  !isDone &&
                  planState.status === "running" &&
                  idx === planState.current_step;
                return (
                  <li
                    key={`${idx}-${step}`}
                    className={`plan-step ${isDone ? "done" : isRunning ? "running" : ""}`}
                  >
                    {isDone ? (
                      <CheckCircle2 size={14} />
                    ) : isRunning ? (
                      <Loader2 size={14} className="spin" />
                    ) : (
                      <Circle size={14} />
                    )}
                    <span>{step}</span>
                  </li>
                );
              })}
            </ul>
          </div>
        )}

        {messages.map((msg, idx) => {
          const isLastMessage = idx === messages.length - 1;
          return (
            <div key={msg.id} className={`msg ${msg.role}`}>
              {msg.role === "user" ? (
                <div>{msg.content}</div>
              ) : msg.role === "tool" ? (
                <ToolActivityCard msg={msg} />
              ) : !msg.content ? (
                isStreaming ? (
                  <div className="thinking-row">
                    <span className="typing">
                      <i />
                      <i />
                      <i />
                    </span>
                    {activityStatus && (
                      <span className="thinking-pill">
                        <Sparkles size={13} /> {activityStatus}
                      </span>
                    )}
                  </div>
                ) : null
              ) : (
                <>
                  {isStreaming && isLastMessage && activityStatus && (
                    <div className="thinking-pill" style={{ marginBottom: 8 }}>
                      <Sparkles size={13} /> {activityStatus}
                    </div>
                  )}
                  <Markdown>{msg.content}</Markdown>
                </>
              )}
              {msg.role === "assistant" && (msg.model_used || msg.key_alias) && (
                <div className="msg-meta mono">
                  {msg.key_alias} · {msg.model_used}
                </div>
              )}
            </div>
          );
        })}

        {pendingInterrupt && !isStreaming && (
          <div className="approval-card">
            <div className="approval-head">
              <ShieldAlert size={16} />
              <strong>Validation humaine requise</strong>
            </div>
            <p style={{ margin: "6px 0 8px" }}>{pendingInterrupt.question}</p>
            {pendingInterrupt.summary && (
              <details className="tool-card" style={{ marginBottom: 10 }}>
                <summary className="tool-summary">
                  <span className="tool-title">Aperçu des résultats collectés</span>
                </summary>
                <div className="tool-body">
                  <div className="tool-result">
                    <Markdown>{pendingInterrupt.summary}</Markdown>
                  </div>
                </div>
              </details>
            )}
            <input
              className="input"
              value={approvalFeedback}
              onChange={(e) => setApprovalFeedback(e.target.value)}
              placeholder="Consigne ou commentaire optionnel pour le rapport final..."
              style={{ marginBottom: 10 }}
            />
            <div className="template-actions">
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => void handleDecision(true)}
              >
                <Check size={14} /> Valider et générer le rapport
              </button>
              <button
                type="button"
                className="btn btn-danger btn-sm"
                onClick={() => void handleDecision(false)}
              >
                <X size={14} /> Refuser
              </button>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      <form className={`chat-input-row glass ${isStreaming ? "busy" : ""}`} onSubmit={handleSubmit}>
        <input
          ref={inputRef}
          className="input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={
            pendingInterrupt
              ? "Validez ou refusez l'étape ci-dessus pour continuer..."
              : isAutonomous
                ? "Décrivez un objectif autonome (ex: Veille sur https://books.toscrape.com/)..."
                : hasScraperTool
                  ? "Collez une URL (ex: https://books.toscrape.com/) ou posez votre question..."
                  : `Envoyer un message à ${agent.name}...`
          }
          aria-label="Message"
          disabled={isStreaming || Boolean(pendingInterrupt)}
        />
        {isStreaming ? (
          <button
            className="btn btn-danger"
            type="button"
            onClick={onStop}
            aria-label="Arrêter l'analyse en cours"
            title="Arrêter l'analyse en cours"
          >
            <Square size={14} fill="currentColor" /> Arrêter
          </button>
        ) : (
          <button
            className="btn btn-primary"
            type="submit"
            disabled={Boolean(pendingInterrupt)}
          >
            Envoyer
          </button>
        )}
      </form>
    </div>
  );
}
