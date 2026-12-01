import ast
from datetime import datetime, timezone
import operator
from typing import Any

from langchain_core.tools import BaseTool, tool

from app.infrastructure.langchain.web_scraper import crawl_website, scrape_url

_SAFE_OPERATORS: dict[type[ast.AST], Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,
}


def _eval_math_node(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPERATORS:
        return float(_SAFE_OPERATORS[type(node.op)](_eval_math_node(node.left), _eval_math_node(node.right)))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPERATORS:
        return float(_SAFE_OPERATORS[type(node.op)](_eval_math_node(node.operand)))
    raise ValueError("Unsupported mathematical expression.")


@tool
def current_datetime() -> str:
    """Return the current UTC date and time in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


@tool
def calculator(expression: str) -> str:
    """Safely evaluate a basic arithmetic expression (e.g. '(12 * 4) + 5')."""
    try:
        tree = ast.parse(expression, mode="eval")
        result = _eval_math_node(tree.body)
        return str(result)
    except Exception as exc:
        return f"Calculation error: {exc}"


@tool
async def web_scrape(
    url: str,
    css_selector: str | None = None,
    extract_links: bool = False,
    extract_tables: bool = False,
    max_chars: int = 8000,
) -> str:
    """Advanced web scraping of a public URL. Extracts metadata, JSON-LD, clean Markdown content, optional CSS selector targets, Markdown tables, and absolute links."""
    try:
        page = await scrape_url(url, css_selector=css_selector)
        return page.format_for_llm(
            max_chars=max_chars,
            include_links=extract_links,
            include_tables=extract_tables,
        )
    except Exception as exc:
        return f"Scraping error: {exc}"


@tool
async def web_crawl(
    start_url: str,
    max_pages: int = 3,
    url_filter: str | None = None,
    max_chars_per_page: int = 3000,
) -> str:
    """Crawl a website starting from start_url and scrape up to max_pages (1-5) same-domain linked pages, optionally filtered by url_filter."""
    try:
        return await crawl_website(
            start_url,
            max_pages=max_pages,
            url_filter=url_filter,
            max_chars_per_page=max_chars_per_page,
        )
    except Exception as exc:
        return f"Crawl error: {exc}"


_TOOL_REGISTRY: dict[str, BaseTool] = {
    "current_datetime": current_datetime,
    "calculator": calculator,
    "web_scrape": web_scrape,
    "web_crawl": web_crawl,
}

_LEGACY_TOOL_ALIASES: dict[str, str] = {
    "web_fetch": "web_scrape",
}


def resolve_tools(tool_names: list[str]) -> list[BaseTool]:
    """Return LangChain tool instances matching the requested tool names."""
    resolved: list[BaseTool] = []
    seen: set[str] = set()
    for name in tool_names:
        canonical = _LEGACY_TOOL_ALIASES.get(name, name)
        if canonical in _TOOL_REGISTRY and canonical not in seen:
            resolved.append(_TOOL_REGISTRY[canonical])
            seen.add(canonical)
    return resolved


def list_tool_metadata() -> list[dict[str, str]]:
    """Return name and description for all registered tools."""
    return [
        {"name": name, "description": tool_obj.description}
        for name, tool_obj in _TOOL_REGISTRY.items()
    ]
