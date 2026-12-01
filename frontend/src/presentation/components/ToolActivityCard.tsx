import {
  AlertCircle,
  Calculator,
  CheckCircle2,
  ChevronRight,
  Clock,
  Compass,
  Globe,
  Loader2,
  Wrench,
} from "lucide-react";
import type { ChatMessage } from "../../domain/models";
import { Markdown } from "./Markdown";

function formatUrlLabel(rawUrl: string): string {
  try {
    const parsed = new URL(rawUrl);
    const path = parsed.pathname === "/" ? "" : parsed.pathname;
    const label = `${parsed.hostname}${path}`;
    return label.length > 48 ? `${label.slice(0, 45)}...` : label;
  } catch {
    return rawUrl.length > 48 ? `${rawUrl.slice(0, 45)}...` : rawUrl;
  }
}

function formatDuration(ms: number | undefined): string | null {
  if (ms === undefined) return null;
  if (ms < 1000) return `${ms} ms`;
  return `${(ms / 1000).toFixed(1)} s`;
}

function getToolIcon(toolName: string | null | undefined) {
  switch (toolName) {
    case "web_scrape":
      return <Globe size={15} />;
    case "web_crawl":
      return <Compass size={15} />;
    case "calculator":
      return <Calculator size={15} />;
    case "current_datetime":
      return <Clock size={15} />;
    default:
      return <Wrench size={15} />;
  }
}

function buildToolTitle(msg: ChatMessage): string {
  const args = msg.tool_args;
  switch (msg.tool_name) {
    case "web_scrape": {
      const url = typeof args?.url === "string" ? formatUrlLabel(args.url) : null;
      const selector = typeof args?.css_selector === "string" && args.css_selector ? args.css_selector : null;
      if (url && selector) return `Extraction (${selector}) sur ${url}`;
      if (url) return `Lecture de ${url}`;
      return "Web scraping (web_scrape)";
    }
    case "web_crawl": {
      const url = typeof args?.start_url === "string" ? formatUrlLabel(args.start_url) : null;
      const filter = typeof args?.url_filter === "string" && args.url_filter ? args.url_filter : null;
      if (url && filter) return `Exploration de ${url} (filtre « ${filter} »)`;
      if (url) return `Exploration de ${url}`;
      return "Exploration multi-pages (web_crawl)";
    }
    case "calculator": {
      const expr = typeof args?.expression === "string" ? args.expression : null;
      return expr ? `Calcul : ${expr}` : "Calculatrice (calculator)";
    }
    case "current_datetime":
      return "Date et heure UTC actuelles";
    default:
      return msg.tool_name ? `Outil : ${msg.tool_name}` : "Exécution d'outil";
  }
}

export function ToolActivityCard({ msg }: { msg: ChatMessage }) {
  const status = msg.tool_status ?? "done";
  const durationLabel = formatDuration(msg.duration_ms);
  const argEntries = msg.tool_args ? Object.entries(msg.tool_args).filter(([, v]) => v !== null && v !== undefined && v !== "") : [];

  return (
    <details className={`tool-card status-${status}`}>
      <summary className="tool-summary">
        <span className="tool-left">
          <ChevronRight size={14} className="tool-chevron" />
          <span className="tool-icon">{getToolIcon(msg.tool_name)}</span>
          <span className="tool-title">{buildToolTitle(msg)}</span>
        </span>
        <span className={`tool-status ${status}`}>
          {status === "running" ? (
            <>
              <Loader2 size={13} className="spin" /> En cours
            </>
          ) : status === "error" ? (
            <>
              <AlertCircle size={13} /> Erreur{durationLabel ? ` · ${durationLabel}` : ""}
            </>
          ) : (
            <>
              <CheckCircle2 size={13} /> Terminé{durationLabel ? ` · ${durationLabel}` : ""}
            </>
          )}
        </span>
      </summary>

      <div className="tool-body">
        {argEntries.length > 0 && (
          <div className="tool-params">
            {argEntries.map(([key, value]) => (
              <span key={key} className="tool-param mono">
                <strong>{key}:</strong> {typeof value === "string" ? value : JSON.stringify(value)}
              </span>
            ))}
          </div>
        )}

        {msg.content ? (
          <div className="tool-result">
            <Markdown>{msg.content}</Markdown>
          </div>
        ) : (
          <p className="muted" style={{ margin: 0, fontSize: 13 }}>
            {status === "running" ? "Exécution de l'outil en cours..." : "Aucun contenu retourné."}
          </p>
        )}
      </div>
    </details>
  );
}
