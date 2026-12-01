import { useState } from "react";
import { Bot, ChevronDown, KeyRound, LogOut, MessageSquare, Plus, Trash2, User as UserIcon } from "lucide-react";
import { useAgentChat } from "../application/useAgentChat";
import { useAgents } from "../application/useAgents";
import { useAuth } from "../application/useAuth";
import { usePoolStatus } from "../application/usePoolStatus";
import type { User } from "../domain/models";
import { AgentForm } from "./components/AgentForm";
import { AuthScreen } from "./components/AuthScreen";
import { ChatPlayground } from "./components/ChatPlayground";
import { PoolMonitor } from "./components/PoolMonitor";
import { ThemeToggle } from "./components/ThemeToggle";

type Tab = "playground" | "create" | "edit" | "pool";

const DEFAULT_MODELS = ["gemini-2.5-flash"];
const DEFAULT_TOOLS = [
  { name: "current_datetime", description: "Return the current UTC date and time." },
  { name: "calculator", description: "Safely evaluate arithmetic expressions." },
  {
    name: "web_scrape",
    description:
      "Advanced web scraping: metadata, JSON-LD, clean Markdown, CSS selectors, tables, and links.",
  },
  {
    name: "web_crawl",
    description: "Crawl up to 5 same-domain linked pages from a starting URL.",
  },
];

function AuthenticatedWorkspace({ user, onLogout }: { user: User; onLogout: () => Promise<void> }) {
  const [activeTab, setActiveTab] = useState<Tab>("playground");
  const [agentsOpen, setAgentsOpen] = useState(false);
  const {
    agents,
    templates,
    selectedAgent,
    selectedAgentId,
    setSelectedAgentId,
    createAgent,
    createAgentFromTemplate,
    updateAgent,
    deleteAgent,
  } = useAgents();
  const {
    sessions,
    messages,
    sessionId,
    isStreaming,
    activityStatus,
    planState,
    pendingInterrupt,
    error: chatError,
    sendMessage,
    resumeExecution,
    stopStreaming,
    resetChat,
    selectSession,
    renameSession,
    deleteSession,
  } = useAgentChat(selectedAgentId);
  const { pool, tools, logs, error: poolError, refreshPool } = usePoolStatus();

  const selectAgent = (id: string) => {
    setSelectedAgentId(id);
    setActiveTab("playground");
    setAgentsOpen(false);
  };

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="side-head">
          <strong className="brand">Agents IA</strong>
          <button className="btn btn-primary btn-sm" onClick={() => setActiveTab("create")}>
            <Plus size={15} /> Nouveau
          </button>
        </div>

        <button
          className="agent-toggle"
          aria-expanded={agentsOpen}
          onClick={() => setAgentsOpen((open) => !open)}
        >
          <Bot size={16} />
          <span>{selectedAgent?.name ?? "Choisir un agent"}</span>
          <ChevronDown size={16} className="chev" />
        </button>
        <div className={`agent-list ${agentsOpen ? "open" : ""}`}>
          {agents.map((agent) => (
            <div
              key={agent.id}
              className={`agent-item ${agent.id === selectedAgentId ? "active" : ""}`}
              role="button"
              tabIndex={0}
              onClick={() => selectAgent(agent.id)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  selectAgent(agent.id);
                }
              }}
            >
              <div className="agent-name">
                <Bot size={16} />
                <span>{agent.name}</span>
              </div>
              <button
                className="btn btn-danger icon-btn"
                onClick={(e) => {
                  e.stopPropagation();
                  void deleteAgent(agent.id);
                }}
                title="Supprimer"
                aria-label={`Supprimer ${agent.name}`}
              >
                <Trash2 size={14} />
              </button>
            </div>
          ))}
        </div>
        <div className="side-foot">
          <div className="user-card">
            <div className="user-meta">
              <UserIcon size={15} />
              <div style={{ minWidth: 0 }}>
                <div className="user-name">{user.username}</div>
                <div className="user-email">{user.email}</div>
              </div>
            </div>
            <button
              className="btn btn-sm icon-btn"
              onClick={() => void onLogout()}
              title="Se déconnecter"
              aria-label="Se déconnecter"
            >
              <LogOut size={15} />
            </button>
          </div>
          <ThemeToggle />
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div className="tabs" role="tablist">
            <button
              className="tab"
              role="tab"
              aria-selected={activeTab === "playground"}
              onClick={() => setActiveTab("playground")}
            >
              <MessageSquare size={15} /> Playground
            </button>
            <button
              className="tab"
              role="tab"
              aria-selected={activeTab === "create"}
              onClick={() => setActiveTab("create")}
            >
              <Plus size={15} /> Studio
            </button>
            <button
              className="tab"
              role="tab"
              aria-selected={activeTab === "pool"}
              onClick={() => {
                void refreshPool();
                setActiveTab("pool");
              }}
            >
              <KeyRound size={15} /> Pool Gemini ({pool?.total_keys ?? 0})
            </button>
          </div>
        </header>

        <section className="content">
          {activeTab === "playground" && (
            <ChatPlayground
              agent={selectedAgent}
              templates={templates}
              sessions={sessions}
              activeSessionId={sessionId}
              messages={messages}
              isStreaming={isStreaming}
              activityStatus={activityStatus}
              planState={planState}
              pendingInterrupt={pendingInterrupt}
              error={chatError}
              onSend={sendMessage}
              onResume={resumeExecution}
              onStop={stopStreaming}
              onReset={resetChat}
              onSelectSession={selectSession}
              onRenameSession={renameSession}
              onDeleteSession={deleteSession}
              onEditAgent={() => setActiveTab("edit")}
              onQuickCreateTemplate={async (templateId) => {
                await createAgentFromTemplate(templateId);
                setActiveTab("playground");
              }}
              onOpenStudio={() => setActiveTab("create")}
            />
          )}

          {activeTab === "create" && (
            <AgentForm
              availableModels={pool?.available_models ?? DEFAULT_MODELS}
              availableTools={tools.length > 0 ? tools : DEFAULT_TOOLS}
              templates={templates}
              onSubmit={async (input) => {
                await createAgent(input);
                setActiveTab("playground");
              }}
              onQuickCreateTemplate={async (templateId) => {
                await createAgentFromTemplate(templateId);
                setActiveTab("playground");
              }}
            />
          )}

          {activeTab === "edit" && selectedAgent && (
            <AgentForm
              initialAgent={selectedAgent}
              availableModels={pool?.available_models ?? DEFAULT_MODELS}
              availableTools={tools.length > 0 ? tools : DEFAULT_TOOLS}
              onSubmit={async (input) => {
                await updateAgent(selectedAgent.id, input);
                setActiveTab("playground");
              }}
              onCancel={() => setActiveTab("playground")}
            />
          )}

          {activeTab === "pool" && (
            <PoolMonitor
              pool={pool}
              logs={logs}
              error={poolError}
              onRefresh={() => void refreshPool()}
            />
          )}
        </section>
      </main>
    </div>
  );
}

export function App() {
  const { user, loading, error, login, register, logout } = useAuth();

  if (loading) {
    return (
      <div className="auth-page">
        <div className="card auth-card" style={{ textAlign: "center" }}>
          <p className="muted" style={{ margin: 0 }}>
            Vérification de la session...
          </p>
        </div>
      </div>
    );
  }

  if (!user) {
    return <AuthScreen externalError={error} onLogin={login} onRegister={register} />;
  }

  return <AuthenticatedWorkspace user={user} onLogout={logout} />;
}
