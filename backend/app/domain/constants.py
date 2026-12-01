from dataclasses import dataclass
from typing import Literal

AgentExecutionMode = Literal["react", "autonomous"]

AVAILABLE_EXECUTION_MODES: tuple[AgentExecutionMode, ...] = ("react", "autonomous")

AVAILABLE_GEMINI_MODELS: tuple[str, ...] = (
    "gemini-2.5-flash",
    "gemini-3-flash-preview",
    "gemini-3.5-flash",
    "gemini-3.6-flash",
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash-lite",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite-preview",
    "gemini-flash-lite-latest",
)

AVAILABLE_TOOL_NAMES: tuple[str, ...] = (
    "current_datetime",
    "calculator",
    "web_scrape",
    "web_crawl",
)


@dataclass(frozen=True)
class AgentTemplate:
    """Built-in starter agent template exposed to the Studio UI."""

    id: str
    name: str
    description: str
    system_prompt: str
    model_name: str
    auto_fallback: bool
    temperature: float
    tools: tuple[str, ...]
    sample_prompts: tuple[str, ...]
    execution_mode: AgentExecutionMode = "react"
    max_steps: int = 4
    require_approval: bool = False


AGENT_TEMPLATES: tuple[AgentTemplate, ...] = (
    AgentTemplate(
        id="web-scraper",
        name="Scraper Web & Analyse",
        description=(
            "Extrait, structure et analyse le contenu, les métadonnées, "
            "les tableaux et les liens de n'importe quel site web public."
        ),
        system_prompt=(
            "Tu es un agent expert en scraping et extraction de données web.\n\n"
            "Règles d'utilisation des outils :\n"
            "- Utilise `web_scrape` pour lire une URL précise. Active `extract_tables=true` dès "
            "que la page contient des prix, catalogues ou données tabulaires, et "
            "`extract_links=true` pour récupérer les liens.\n"
            "- Utilise `css_selector` sur `web_scrape` lorsque l'utilisateur cible une section "
            "ou un bloc spécifique de la page.\n"
            "- Utilise `web_crawl` pour explorer plusieurs pages d'un même domaine (jusqu'à 5 pages) "
            "avec `url_filter` si un thème ou un chemin est précisé.\n\n"
            "Exigences de qualité :\n"
            "- Ne devine et n'invente jamais de données absentes du contenu réellement scrapé.\n"
            "- Cite systématiquement les URLs exactes des pages analysées.\n"
            "- Si une page est inaccessible, bloquée ou renvoie une erreur, indique-le clairement.\n"
            "- Restitue les résultats en Markdown clair (tableaux, listes structurées, synthèse)."
        ),
        model_name=AVAILABLE_GEMINI_MODELS[0],
        auto_fallback=True,
        temperature=0.2,
        tools=("web_scrape", "web_crawl", "current_datetime"),
        sample_prompts=(
            "Scrape https://books.toscrape.com/ et liste les livres affichés (titre, prix, disponibilité) dans un tableau Markdown.",
            "Explore https://quotes.toscrape.com/ avec web_crawl (max 3 pages) et résume les citations et auteurs.",
            "Analyse https://news.ycombinator.com/ et extrais les 10 premiers titres avec leurs URLs.",
        ),
    ),
    AgentTemplate(
        id="autonomous-scraper",
        name="Agent Autonome de Veille Web",
        description=(
            "Décompose un objectif en plan d'action, scrape plusieurs pages de façon autonome, "
            "évalue sa progression et demande validation avant le rapport final."
        ),
        system_prompt=(
            "Tu es un agent autonome de veille et d'analyse web piloté par LangGraph.\n"
            "Pour chaque étape du plan :\n"
            "- Utilise `web_scrape` et `web_crawl` pour collecter des preuves factuelles.\n"
            "- Vérifie les chiffres avec `calculator` si nécessaire.\n"
            "- Reste strictement factuel : cite les URLs exactes et ne fabrique aucune donnée.\n"
            "- Produis une synthèse finale claire, structurée en Markdown."
        ),
        model_name=AVAILABLE_GEMINI_MODELS[0],
        auto_fallback=True,
        temperature=0.2,
        tools=("web_scrape", "web_crawl", "calculator", "current_datetime"),
        execution_mode="autonomous",
        max_steps=4,
        require_approval=True,
        sample_prompts=(
            "Fais une veille autonome sur https://books.toscrape.com/ : identifie les livres visibles sous 20£ et prépare un rapport comparatif.",
            "Explore https://quotes.toscrape.com/ en plusieurs étapes et dresse une synthèse des citations et auteurs principaux.",
        ),
    ),
    AgentTemplate(
        id="web-audit",
        name="Audit SEO & Structure Web",
        description=(
            "Inspecte les balises méta, JSON-LD, hiérarchie de titres, liens et "
            "tableaux d'un site web pour évaluer sa structure."
        ),
        system_prompt=(
            "Tu es un auditeur technique web et SEO.\n"
            "Utilise `web_scrape` (avec `extract_links=true` et `extract_tables=true`) et "
            "`web_crawl` pour analyser la structure HTML d'un site public.\n"
            "Évalue : titre, description, URL canonique, langue, données structurées JSON-LD, "
            "hiérarchie des titres (H1-H6), qualité des liens et présence de tableaux.\n"
            "Fournis un rapport structuré avec points forts, anomalies détectées et actions concrètes."
        ),
        model_name=AVAILABLE_GEMINI_MODELS[0],
        auto_fallback=True,
        temperature=0.2,
        tools=("web_scrape", "web_crawl"),
        sample_prompts=(
            "Fais un audit SEO et structurel complet de https://example.com",
            "Extrais les métadonnées, JSON-LD et liens principaux de https://books.toscrape.com/",
        ),
    ),
)
