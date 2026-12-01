import { FormEvent, useEffect, useState } from "react";
import { Bot, Globe, Sparkles } from "lucide-react";
import type {
  Agent,
  AgentCreateInput,
  AgentExecutionMode,
  AgentTemplate,
  ToolMetadata,
} from "../../domain/models";

interface AgentFormProps {
  initialAgent?: Agent | null;
  availableModels: string[];
  availableTools: ToolMetadata[];
  templates?: AgentTemplate[];
  onSubmit: (input: AgentCreateInput) => Promise<unknown>;
  onQuickCreateTemplate?: (templateId: string) => Promise<unknown>;
  onCancel?: () => void;
}

export function AgentForm({
  initialAgent,
  availableModels,
  availableTools,
  templates = [],
  onSubmit,
  onQuickCreateTemplate,
  onCancel,
}: AgentFormProps) {
  const [name, setName] = useState(initialAgent?.name ?? "");
  const [description, setDescription] = useState(initialAgent?.description ?? "");
  const [systemPrompt, setSystemPrompt] = useState(
    initialAgent?.system_prompt ??
      "Tu es un assistant IA précis et structuré. Utilise tes outils lorsque nécessaire."
  );
  const [modelName, setModelName] = useState(
    initialAgent?.model_name ?? availableModels[0] ?? "gemini-2.5-flash"
  );
  const [autoFallback, setAutoFallback] = useState(initialAgent?.auto_fallback ?? true);
  const [temperature, setTemperature] = useState(initialAgent?.temperature ?? 0.3);
  const [tools, setTools] = useState<string[]>(
    initialAgent?.tools ?? ["current_datetime", "calculator"]
  );
  const [executionMode, setExecutionMode] = useState<AgentExecutionMode>(
    initialAgent?.execution_mode ?? "react"
  );
  const [maxSteps, setMaxSteps] = useState(initialAgent?.max_steps ?? 4);
  const [requireApproval, setRequireApproval] = useState(
    initialAgent?.require_approval ?? false
  );
  const [selectedTemplateId, setSelectedTemplateId] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [quickCreatingId, setQuickCreatingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setName(initialAgent?.name ?? "");
    setDescription(initialAgent?.description ?? "");
    setSystemPrompt(
      initialAgent?.system_prompt ??
        "Tu es un assistant IA précis et structuré. Utilise tes outils lorsque nécessaire."
    );
    setModelName(initialAgent?.model_name ?? availableModels[0] ?? "gemini-2.5-flash");
    setAutoFallback(initialAgent?.auto_fallback ?? true);
    setTemperature(initialAgent?.temperature ?? 0.3);
    setTools(initialAgent?.tools ?? ["current_datetime", "calculator"]);
    setExecutionMode(initialAgent?.execution_mode ?? "react");
    setMaxSteps(initialAgent?.max_steps ?? 4);
    setRequireApproval(initialAgent?.require_approval ?? false);
    setSelectedTemplateId(null);
  }, [initialAgent, availableModels]);

  const applyTemplate = (tpl: AgentTemplate) => {
    setSelectedTemplateId(tpl.id);
    setName(tpl.name);
    setDescription(tpl.description);
    setSystemPrompt(tpl.system_prompt);
    setModelName(
      availableModels.includes(tpl.model_name) ? tpl.model_name : (availableModels[0] ?? tpl.model_name)
    );
    setAutoFallback(tpl.auto_fallback);
    setTemperature(tpl.temperature);
    setTools([...tpl.tools]);
    setExecutionMode(tpl.execution_mode ?? "react");
    setMaxSteps(tpl.max_steps ?? 4);
    setRequireApproval(tpl.require_approval ?? false);
    setError(null);
  };

  const handleQuickCreate = async (tpl: AgentTemplate) => {
    setError(null);
    setQuickCreatingId(tpl.id);
    try {
      if (onQuickCreateTemplate) {
        await onQuickCreateTemplate(tpl.id);
      } else {
        await onSubmit({
          name: tpl.name,
          description: tpl.description,
          system_prompt: tpl.system_prompt,
          model_name: tpl.model_name,
          auto_fallback: tpl.auto_fallback,
          temperature: tpl.temperature,
          tools: [...tpl.tools],
          execution_mode: tpl.execution_mode ?? "react",
          max_steps: tpl.max_steps ?? 4,
          require_approval: tpl.require_approval ?? false,
        });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur lors de la création");
    } finally {
      setQuickCreatingId(null);
    }
  };

  const toggleTool = (toolName: string) => {
    setTools((prev) =>
      prev.includes(toolName) ? prev.filter((item) => item !== toolName) : [...prev, toolName]
    );
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await onSubmit({
        name,
        description,
        system_prompt: systemPrompt,
        model_name: modelName,
        auto_fallback: autoFallback,
        temperature,
        tools,
        execution_mode: executionMode,
        max_steps: maxSteps,
        require_approval: requireApproval,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur lors de l'enregistrement");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form className="bento" onSubmit={handleSubmit}>
      <header className="cell span-all">
        <h2>
          {initialAgent ? `Modifier : ${initialAgent.name}` : "Créer un agent IA (LangGraph + Gemini)"}
        </h2>
        {error && <p className="error">{error}</p>}
      </header>

      {!initialAgent && templates.length > 0 && (
        <section className="cell span-all">
          <div className="cell-head" style={{ marginBottom: 10 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Sparkles size={16} />
              <h3>Modèles prêts à l'emploi</h3>
            </div>
            <span className="muted" style={{ fontSize: 13 }}>
              Préremplissez le formulaire ou créez l'agent directement pour tester.
            </span>
          </div>
          <div className="template-grid">
            {templates.map((tpl) => (
              <div
                key={tpl.id}
                className={`template-card ${selectedTemplateId === tpl.id ? "active" : ""}`}
              >
                <div className="template-head">
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    {tpl.execution_mode === "autonomous" ? <Bot size={16} /> : <Globe size={16} />}
                    <strong>{tpl.name}</strong>
                  </div>
                  <span className={`badge mono ${tpl.execution_mode === "autonomous" ? "ok" : ""}`}>
                    {tpl.execution_mode === "autonomous" ? "Autonome" : `${tpl.tools.length} outils`}
                  </span>
                </div>
                <p className="muted" style={{ margin: "6px 0 10px", fontSize: 13 }}>
                  {tpl.description}
                </p>
                <div className="template-tools">
                  {tpl.tools.map((t) => (
                    <span key={t} className="tool-chip mono">
                      {t}
                    </span>
                  ))}
                </div>
                <div className="template-actions">
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => applyTemplate(tpl)}
                    disabled={submitting || quickCreatingId !== null}
                  >
                    Préremplir
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() => void handleQuickCreate(tpl)}
                    disabled={submitting || quickCreatingId !== null}
                  >
                    {quickCreatingId === tpl.id ? "Création..." : "Créer en 1 clic"}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="cell cell-col span-3">
        <div className="field">
          <label htmlFor="agent-name">Nom de l'agent</label>
          <input
            id="agent-name"
            className="input"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Ex : Agent Autonome de Veille Web"
            required
          />
        </div>
        <div className="field grow">
          <label htmlFor="agent-desc">Description</label>
          <textarea
            id="agent-desc"
            className="textarea"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Rôle court de l'agent"
          />
        </div>
      </section>

      <section className="cell span-3">
        <div className="field">
          <label htmlFor="agent-mode">Architecture LangGraph</label>
          <select
            id="agent-mode"
            className="select"
            value={executionMode}
            onChange={(e) => setExecutionMode(e.target.value as AgentExecutionMode)}
          >
            <option value="react">Conversationnel (ReAct)</option>
            <option value="autonomous">Autonome (Plan → Exécution → Critique)</option>
          </select>
        </div>

        {executionMode === "autonomous" && (
          <>
            <div className="field">
              <label htmlFor="agent-steps">Étapes autonomes max : {maxSteps}</label>
              <input
                id="agent-steps"
                type="range"
                min="1"
                max="8"
                step="1"
                value={maxSteps}
                onChange={(e) => setMaxSteps(Number(e.target.value))}
              />
            </div>
            <div className="field">
              <label className="switch-row">
                <input
                  type="checkbox"
                  checked={requireApproval}
                  onChange={(e) => setRequireApproval(e.target.checked)}
                />
                <span>Pause validation humaine (interrupt) avant le rapport final</span>
              </label>
            </div>
          </>
        )}

        <div className="field">
          <label htmlFor="agent-model">Modèle Gemini préféré</label>
          <select
            id="agent-model"
            className="select mono"
            value={modelName}
            onChange={(e) => setModelName(e.target.value)}
          >
            {availableModels.map((model) => (
              <option key={model} value={model}>
                {model}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label className="switch-row">
            <input
              type="checkbox"
              checked={autoFallback}
              onChange={(e) => setAutoFallback(e.target.checked)}
            />
            <span>Basculer sur un autre modèle ou une autre clé en cas de quota (429)</span>
          </label>
        </div>
        <div className="field">
          <label htmlFor="agent-temp">Température : {temperature}</label>
          <input
            id="agent-temp"
            type="range"
            min="0"
            max="2"
            step="0.1"
            value={temperature}
            onChange={(e) => setTemperature(Number(e.target.value))}
          />
        </div>
      </section>

      <section className="cell span-all">
        <div className="field">
          <label>Outils LangChain</label>
          <div className="tools-grid">
            {availableTools.map((tool) => (
              <label key={tool.name} className="tool">
                <input
                  type="checkbox"
                  checked={tools.includes(tool.name)}
                  onChange={() => toggleTool(tool.name)}
                />
                <span>
                  <strong className="mono">{tool.name}</strong>
                  <small>{tool.description}</small>
                </span>
              </label>
            ))}
          </div>
        </div>
      </section>

      <section className="cell span-all">
        <div className="field">
          <label htmlFor="agent-prompt">Prompt système</label>
          <textarea
            id="agent-prompt"
            className="textarea"
            value={systemPrompt}
            onChange={(e) => setSystemPrompt(e.target.value)}
            required
          />
        </div>
      </section>

      <div className="form-actions glass span-all">
        <button className="btn btn-primary" type="submit" disabled={submitting}>
          {submitting
            ? "Enregistrement..."
            : initialAgent
              ? "Enregistrer les modifications"
              : "Créer l'agent"}
        </button>
        {onCancel && (
          <button className="btn" type="button" onClick={onCancel}>
            Annuler
          </button>
        )}
      </div>
    </form>
  );
}
