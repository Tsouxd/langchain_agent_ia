import { useCallback, useEffect, useState } from "react";
import type { Agent, AgentCreateInput, AgentTemplate, AgentUpdateInput } from "../domain/models";
import { apiClient } from "../infrastructure/apiClient";

const FALLBACK_TEMPLATES: AgentTemplate[] = [
  {
    id: "web-scraper",
    name: "Scraper Web & Analyse",
    description:
      "Extrait, structure et analyse le contenu, les métadonnées, les tableaux et les liens de n'importe quel site web public.",
    system_prompt:
      "Tu es un agent expert en scraping et extraction de données web. Utilise web_scrape et web_crawl pour lire les URLs demandées, cite tes sources et restitue les données clairement en Markdown.",
    model_name: "gemini-2.5-flash",
    auto_fallback: true,
    temperature: 0.2,
    tools: ["web_scrape", "web_crawl", "current_datetime"],
    execution_mode: "react",
    max_steps: 4,
    require_approval: false,
    sample_prompts: [
      "Scrape https://books.toscrape.com/ et liste les livres affichés (titre, prix, disponibilité) dans un tableau Markdown.",
      "Explore https://quotes.toscrape.com/ avec web_crawl (max 3 pages) et résume les citations et auteurs.",
      "Analyse https://news.ycombinator.com/ et extrais les 10 premiers titres avec leurs URLs.",
    ],
  },
  {
    id: "autonomous-scraper",
    name: "Agent Autonome de Veille Web",
    description:
      "Décompose un objectif en plan d'action, scrape plusieurs pages de façon autonome, évalue sa progression et demande validation avant le rapport final.",
    system_prompt:
      "Tu es un agent autonome de veille et d'analyse web piloté par LangGraph. Utilise web_scrape, web_crawl et calculator pour collecter des preuves factuelles et synthétiser un rapport Markdown.",
    model_name: "gemini-2.5-flash",
    auto_fallback: true,
    temperature: 0.2,
    tools: ["web_scrape", "web_crawl", "calculator", "current_datetime"],
    execution_mode: "autonomous",
    max_steps: 4,
    require_approval: true,
    sample_prompts: [
      "Fais une veille autonome sur https://books.toscrape.com/ : identifie les livres visibles sous 20£ et prépare un rapport comparatif.",
      "Explore https://quotes.toscrape.com/ en plusieurs étapes et dresse une synthèse des citations et auteurs principaux.",
    ],
  },
];

export function useAgents() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [templates, setTemplates] = useState<AgentTemplate[]>(FALLBACK_TEMPLATES);
  const [selectedAgentId, setSelectedAgentId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refreshAgents = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [agentsData, templatesData] = await Promise.all([
        apiClient.listAgents(),
        apiClient.listAgentTemplates().catch(() => FALLBACK_TEMPLATES),
      ]);
      setAgents(agentsData);
      if (templatesData.length > 0) {
        setTemplates(templatesData);
      }
      setSelectedAgentId((prev) => prev ?? agentsData[0]?.id ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load agents");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshAgents();
  }, [refreshAgents]);

  const createAgent = useCallback(async (input: AgentCreateInput) => {
    const created = await apiClient.createAgent(input);
    setAgents((prev) => [created, ...prev]);
    setSelectedAgentId(created.id);
    return created;
  }, []);

  const createAgentFromTemplate = useCallback(async (templateId: string, name?: string) => {
    const created = await apiClient.createAgentFromTemplate(templateId, name);
    setAgents((prev) => [created, ...prev]);
    setSelectedAgentId(created.id);
    return created;
  }, []);

  const updateAgent = useCallback(async (agentId: string, input: AgentUpdateInput) => {
    const updated = await apiClient.updateAgent(agentId, input);
    setAgents((prev) => prev.map((a) => (a.id === agentId ? updated : a)));
    return updated;
  }, []);

  const deleteAgent = useCallback(async (agentId: string) => {
    await apiClient.deleteAgent(agentId);
    setAgents((prev) => {
      const next = prev.filter((a) => a.id !== agentId);
      setSelectedAgentId((current) => (current === agentId ? next[0]?.id ?? null : current));
      return next;
    });
  }, []);

  const selectedAgent = agents.find((a) => a.id === selectedAgentId) ?? null;

  return {
    agents,
    templates,
    selectedAgent,
    selectedAgentId,
    setSelectedAgentId,
    loading,
    error,
    refreshAgents,
    createAgent,
    createAgentFromTemplate,
    updateAgent,
    deleteAgent,
  };
}
