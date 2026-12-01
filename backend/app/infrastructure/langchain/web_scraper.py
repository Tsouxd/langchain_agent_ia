from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import ipaddress
import json
import re
import socket
from typing import Any
from urllib.parse import urljoin, urlparse

from bs4 import (
    BeautifulSoup,
    Comment,
    Declaration,
    Doctype,
    NavigableString,
    ProcessingInstruction,
    Tag,
)
import httpx

_DEFAULT_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/132.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
    "Accept-Language": "fr-FR,fr;q=0.9,en-US;q=0.8,en;q=0.7",
}

_NOISE_TAGS = (
    "script",
    "style",
    "noscript",
    "svg",
    "iframe",
    "template",
    "canvas",
    "video",
    "audio",
)
_LAYOUT_BOILERPLATE_TAGS = ("nav", "footer", "aside")
_MAX_DOWNLOAD_BYTES = 2_000_000
_WHITESPACE_RE = re.compile(r"[ \t]+")
_INLINE_WHITESPACE_RE = re.compile(r"\s+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_BLOCKED_HOSTNAMES = {"localhost", "localhost.localdomain"}


@dataclass
class ScrapedLink:
    text: str
    url: str


@dataclass
class ScrapedPage:
    url: str
    status_code: int
    content_type: str
    title: str = ""
    description: str = ""
    canonical_url: str = ""
    author: str = ""
    published_at: str = ""
    language: str = ""
    json_ld: list[dict[str, Any]] = field(default_factory=list)
    content_markdown: str = ""
    tables: list[str] = field(default_factory=list)
    links: list[ScrapedLink] = field(default_factory=list)

    def format_for_llm(
        self,
        *,
        max_chars: int = 8000,
        include_links: bool = False,
        include_tables: bool = False,
    ) -> str:
        header_section = f"# Scraped Page: {self.url}"
        before_content: list[str] = [header_section]

        meta_lines: list[str] = []
        if self.title:
            meta_lines.append(f"- **Title**: {self.title}")
        if self.description:
            meta_lines.append(f"- **Description**: {self.description}")
        if self.canonical_url and self.canonical_url != self.url:
            meta_lines.append(f"- **Canonical URL**: {self.canonical_url}")
        if self.author:
            meta_lines.append(f"- **Author**: {self.author}")
        if self.published_at:
            meta_lines.append(f"- **Published**: {self.published_at}")
        if self.language:
            meta_lines.append(f"- **Language**: {self.language}")
        if meta_lines:
            before_content.append("## Metadata\n" + "\n".join(meta_lines))

        if self.json_ld:
            json_ld_preview = json.dumps(self.json_ld, ensure_ascii=False, indent=2)[:1500]
            before_content.append(f"## Structured Data (JSON-LD)\n```json\n{json_ld_preview}\n```")

        after_content: list[str] = []
        if include_tables and self.tables:
            rendered_tables = "\n\n".join(
                f"### Table {idx}\n{table_md}" for idx, table_md in enumerate(self.tables, start=1)
            )
            after_content.append(f"## Extracted Tables\n{rendered_tables}")

        if include_links and self.links:
            rendered_links = "\n".join(
                f"- [{link.text or link.url}]({link.url})" for link in self.links[:40]
            )
            after_content.append(
                f"## Extracted Links ({len(self.links)} total, showing up to 40)\n{rendered_links}"
            )

        sections = [*before_content]
        if self.content_markdown:
            sections.append(f"## Content\n{self.content_markdown}")
        sections.extend(after_content)

        full_text = "\n\n".join(sections)
        limit = max(500, min(max_chars, 20000))
        if len(full_text) <= limit:
            return full_text

        if self.content_markdown:
            static_text = "\n\n".join([*before_content, *after_content])
            truncation_marker = "\n\n[... truncated]"
            content_prefix = "## Content\n"
            overhead = (
                len(static_text)
                + (2 if static_text else 0)
                + len(content_prefix)
                + len(truncation_marker)
            )
            content_budget = limit - overhead
            if content_budget >= 100:
                trimmed_content = (
                    self.content_markdown[:content_budget].rstrip() + truncation_marker
                )
                rebuilt = [*before_content, f"{content_prefix}{trimmed_content}", *after_content]
                return "\n\n".join(rebuilt)

        return full_text[:limit].rstrip() + "\n\n[... truncated]"


def _ensure_public_ip(
    ip: ipaddress.IPv4Address | ipaddress.IPv6Address, raw_label: str
) -> None:
    if (
        not ip.is_global
        or ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    ):
        raise ValueError(f"Blocked private or reserved IP address: {raw_label}")


def validate_public_url(url: str) -> str:
    """Validate HTTP(S) URL and reject obvious local/private SSRF targets."""
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Invalid URL: must be a valid http:// or https:// URL.")

    hostname = (parsed.hostname or "").lower().strip(".")
    if not hostname:
        raise ValueError("Invalid URL: missing hostname.")
    if hostname in _BLOCKED_HOSTNAMES or hostname.endswith((".local", ".internal", ".localhost")):
        raise ValueError(f"Blocked URL host: {hostname}")

    try:
        ip = ipaddress.ip_address(hostname)
    except ValueError:
        return cleaned

    _ensure_public_ip(ip, hostname)
    return cleaned


async def validate_public_hostname_dns(url: str) -> None:
    """Resolve hostname via DNS and block targets resolving to private/reserved IPs."""
    parsed = urlparse(url)
    hostname = (parsed.hostname or "").lower().strip(".")
    if not hostname:
        return
    try:
        ipaddress.ip_address(hostname)
        return
    except ValueError:
        pass

    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except OSError:
        return

    for info in infos:
        sockaddr = info[4]
        if not sockaddr:
            continue
        raw_ip = str(sockaddr[0]).split("%", 1)[0]
        try:
            ip = ipaddress.ip_address(raw_ip)
        except ValueError:
            continue
        _ensure_public_ip(ip, f"{hostname} -> {raw_ip}")


async def _validate_httpx_request(request: httpx.Request) -> None:
    url = str(request.url)
    validate_public_url(url)
    await validate_public_hostname_dns(url)


def _clean_inline(text: str) -> str:
    return _INLINE_WHITESPACE_RE.sub(" ", text).strip()


def _extract_meta_content(soup: BeautifulSoup, *selectors: tuple[str, str]) -> str:
    for attr_name, attr_value in selectors:
        tag = soup.find("meta", attrs={attr_name: attr_value})
        if isinstance(tag, Tag):
            content = tag.get("content")
            if isinstance(content, str) and content.strip():
                return _clean_inline(content)
    return ""


def _extract_json_ld(soup: BeautifulSoup) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text()
        if not raw or not raw.strip():
            continue
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            items.append(parsed)
        elif isinstance(parsed, list):
            items.extend(item for item in parsed if isinstance(item, dict))
    return items[:3]


def _render_table_markdown(table: Tag) -> str:
    rows: list[list[str]] = []
    for tr in table.find_all("tr"):
        cells = [
            _clean_inline(cell.get_text(" ", strip=True)).replace("|", "\\|")
            for cell in tr.find_all(["th", "td"])
        ]
        if any(cells):
            rows.append(cells)

    if not rows:
        return ""

    col_count = max(len(r) for r in rows)
    normalized = [r + [""] * (col_count - len(r)) for r in rows]
    header = normalized[0]
    separator = ["---"] * col_count
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(separator) + " |",
    ]
    for row in normalized[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _node_to_markdown(node: Tag | NavigableString, base_url: str) -> str:
    if isinstance(node, (Comment, Doctype, ProcessingInstruction, Declaration)):
        return ""

    if isinstance(node, NavigableString):
        return _WHITESPACE_RE.sub(" ", str(node))

    if not isinstance(node, Tag):
        return ""

    name = node.name.lower()
    if name in _NOISE_TAGS:
        return ""

    style = str(node.get("style") or "").lower().replace(" ", "")
    if node.get("aria-hidden") == "true" or "display:none" in style or "visibility:hidden" in style:
        return ""

    if name in {"h1", "h2", "h3", "h4", "h5", "h6"}:
        level = int(name[1])
        text = _clean_inline(node.get_text(" ", strip=True))
        return f"\n\n{'#' * level} {text}\n\n" if text else ""

    if name == "br":
        return "\n"

    if name == "hr":
        return "\n\n---\n\n"

    if name == "pre":
        code_text = node.get_text("\n", strip=False).strip("\n")
        return f"\n\n```\n{code_text}\n```\n\n" if code_text else ""

    if name == "code" and (not node.parent or node.parent.name.lower() != "pre"):
        code_text = _clean_inline(node.get_text(" ", strip=True))
        return f"`{code_text}`" if code_text else ""

    if name == "blockquote":
        inner = _clean_markdown("".join(_node_to_markdown(c, base_url) for c in node.children))
        if not inner:
            return ""
        quoted = "\n".join(f"> {line}" for line in inner.splitlines())
        return f"\n\n{quoted}\n\n"

    if name == "table":
        table_md = _render_table_markdown(node)
        return f"\n\n{table_md}\n\n" if table_md else ""

    if name in {"ul", "ol"}:
        items_md: list[str] = []
        for idx, li in enumerate(node.find_all("li", recursive=False), start=1):
            item_text = _clean_markdown("".join(_node_to_markdown(c, base_url) for c in li.children))
            item_text = item_text.replace("\n", " ").strip()
            if item_text:
                prefix = f"{idx}." if name == "ol" else "-"
                items_md.append(f"{prefix} {item_text}")
        return ("\n\n" + "\n".join(items_md) + "\n\n") if items_md else ""

    if name == "a":
        href = str(node.get("href") or "").strip()
        label = _clean_inline(node.get_text(" ", strip=True))
        if not label:
            return ""
        if href and not href.startswith(("#", "javascript:", "mailto:", "tel:")):
            abs_url = urljoin(base_url, href)
            return f"[{label}]({abs_url})"
        return label

    if name in {"p", "section", "article", "header", "div", "li", "figcaption"}:
        inner = "".join(_node_to_markdown(c, base_url) for c in node.children)
        if not inner.strip():
            return ""
        if name in {"p", "section", "article"}:
            return f"\n\n{inner.strip()}\n\n"
        return f"\n{inner.strip()}\n"

    return "".join(_node_to_markdown(c, base_url) for c in node.children)


def _clean_markdown(raw: str) -> str:
    lines = [line.rstrip() for line in raw.splitlines()]
    joined = "\n".join(lines)
    joined = _MULTI_NEWLINE_RE.sub("\n\n", joined)
    return joined.strip()


def _extract_links(container: Tag, base_url: str) -> list[ScrapedLink]:
    seen: set[str] = set()
    links: list[ScrapedLink] = []
    for anchor in container.find_all("a", href=True):
        href = str(anchor["href"]).strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        abs_url = urljoin(base_url, href).split("#", 1)[0]
        parsed = urlparse(abs_url)
        if parsed.scheme not in {"http", "https"} or abs_url in seen:
            continue
        seen.add(abs_url)
        text = _clean_inline(anchor.get_text(" ", strip=True))
        links.append(ScrapedLink(text=text[:120], url=abs_url))
    return links


def parse_html_document(
    html: str,
    *,
    url: str,
    status_code: int = 200,
    content_type: str = "text/html",
    css_selector: str | None = None,
) -> ScrapedPage:
    """Parse HTML into structured metadata, Markdown content, tables, and links."""
    soup = BeautifulSoup(html, "html.parser")

    json_ld = _extract_json_ld(soup)
    title_tag = soup.find("title")
    title = (
        _clean_inline(title_tag.get_text(" ", strip=True))
        if isinstance(title_tag, Tag)
        else ""
    ) or _extract_meta_content(soup, ("property", "og:title"), ("name", "twitter:title"))
    description = _extract_meta_content(
        soup,
        ("name", "description"),
        ("property", "og:description"),
        ("name", "twitter:description"),
    )
    author = _extract_meta_content(soup, ("name", "author"), ("property", "article:author"))
    published_at = _extract_meta_content(
        soup,
        ("property", "article:published_time"),
        ("name", "pubdate"),
        ("name", "date"),
    )
    if not published_at:
        time_tag = soup.find("time", attrs={"datetime": True})
        if isinstance(time_tag, Tag):
            published_at = str(time_tag.get("datetime", "")).strip()

    canonical_tag = soup.find("link", attrs={"rel": lambda v: v and "canonical" in v})
    canonical_url = (
        urljoin(url, str(canonical_tag.get("href", "")).strip())
        if isinstance(canonical_tag, Tag) and canonical_tag.get("href")
        else ""
    )

    html_tag = soup.find("html")
    language = str(html_tag.get("lang", "")).strip() if isinstance(html_tag, Tag) else ""

    for tag in soup.find_all(_NOISE_TAGS):
        tag.decompose()

    links_root: Tag = soup.body if isinstance(soup.body, Tag) else soup
    all_links = _extract_links(links_root, url)

    if css_selector:
        selected = soup.select(css_selector)
        rendered_blocks = [_clean_markdown(_node_to_markdown(el, url)) for el in selected]
        content_markdown = "\n\n---\n\n".join(block for block in rendered_blocks if block)
        if not content_markdown:
            content_markdown = f"[No elements matched CSS selector: {css_selector}]"
        table_tags: list[Tag] = []
        for el in selected:
            if el.name and el.name.lower() == "table":
                table_tags.append(el)
            else:
                table_tags.extend(el.find_all("table"))
    else:
        target_container: Tag = soup.body if isinstance(soup.body, Tag) else soup
        for candidate_selector in ("main", "article", "[role='main']"):
            candidate = soup.select_one(candidate_selector)
            if (
                isinstance(candidate, Tag)
                and len(_clean_inline(candidate.get_text(" ", strip=True))) >= 200
            ):
                target_container = candidate
                break

        for noise_tag in target_container.find_all(_LAYOUT_BOILERPLATE_TAGS):
            noise_tag.decompose()

        content_markdown = _clean_markdown(_node_to_markdown(target_container, url))
        table_tags = list(target_container.find_all("table"))

    tables = [md for t in table_tags if (md := _render_table_markdown(t))]

    return ScrapedPage(
        url=url,
        status_code=status_code,
        content_type=content_type,
        title=title,
        description=description,
        canonical_url=canonical_url,
        author=author,
        published_at=published_at,
        language=language,
        json_ld=json_ld,
        content_markdown=content_markdown,
        tables=tables,
        links=all_links,
    )


async def scrape_url(
    url: str,
    *,
    css_selector: str | None = None,
    client: httpx.AsyncClient | None = None,
    timeout: float = 15.0,
) -> ScrapedPage:
    """Fetch a public web page and return structured extracted content."""
    validated_url = validate_public_url(url)

    owns_client = client is None
    if owns_client:
        await validate_public_hostname_dns(validated_url)

    active_client = client or httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=True,
        headers=_DEFAULT_HEADERS,
        event_hooks={"request": [_validate_httpx_request]},
    )

    try:
        response = await active_client.get(validated_url)
        response.raise_for_status()
        final_url = str(response.url)
        validate_public_url(final_url)

        content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
        raw_bytes = response.content[:_MAX_DOWNLOAD_BYTES]
        encoding = response.encoding or "utf-8"
        text = raw_bytes.decode(encoding, errors="replace")

        if "json" in content_type:
            try:
                formatted = json.dumps(json.loads(text), ensure_ascii=False, indent=2)
            except json.JSONDecodeError:
                formatted = text
            return ScrapedPage(
                url=final_url,
                status_code=response.status_code,
                content_type=content_type or "application/json",
                content_markdown=f"```json\n{formatted}\n```",
            )

        if content_type and "html" not in content_type and "xml" not in content_type:
            return ScrapedPage(
                url=final_url,
                status_code=response.status_code,
                content_type=content_type,
                content_markdown=text.strip(),
            )

        return parse_html_document(
            text,
            url=final_url,
            status_code=response.status_code,
            content_type=content_type or "text/html",
            css_selector=css_selector,
        )
    finally:
        if owns_client:
            await active_client.aclose()


async def crawl_website(
    start_url: str,
    *,
    max_pages: int = 3,
    url_filter: str | None = None,
    max_chars_per_page: int = 3000,
    client: httpx.AsyncClient | None = None,
) -> str:
    """Crawl a starting URL and up to max_pages same-domain linked pages."""
    bounded_max_pages = max(1, min(max_pages, 5))
    owns_client = client is None
    active_client = client or httpx.AsyncClient(
        timeout=15.0,
        follow_redirects=True,
        headers=_DEFAULT_HEADERS,
        event_hooks={"request": [_validate_httpx_request]},
    )

    try:
        root_page = await scrape_url(start_url, client=active_client)
        root_host = (urlparse(root_page.url).hostname or "").lower()

        candidate_urls: list[str] = []
        seen: set[str] = {root_page.url.rstrip("/")}
        filter_lower = url_filter.lower().strip() if url_filter else ""

        for link in root_page.links:
            normalized = link.url.rstrip("/")
            if normalized in seen:
                continue
            link_host = (urlparse(link.url).hostname or "").lower()
            if link_host != root_host:
                continue
            if (
                filter_lower
                and filter_lower not in link.url.lower()
                and filter_lower not in link.text.lower()
            ):
                continue
            seen.add(normalized)
            candidate_urls.append(link.url)
            if len(candidate_urls) >= bounded_max_pages - 1:
                break

        semaphore = asyncio.Semaphore(3)

        async def _fetch_subpage(target_url: str) -> tuple[str, ScrapedPage | str]:
            async with semaphore:
                try:
                    page = await scrape_url(target_url, client=active_client)
                    return target_url, page
                except Exception as exc:
                    return target_url, f"Error scraping {target_url}: {exc}"

        sub_results = await asyncio.gather(*(_fetch_subpage(u) for u in candidate_urls))

        blocks: list[str] = [
            root_page.format_for_llm(max_chars=max_chars_per_page, include_links=True)
        ]
        for target_url, result in sub_results:
            if isinstance(result, ScrapedPage):
                blocks.append(result.format_for_llm(max_chars=max_chars_per_page))
            else:
                blocks.append(f"# Failed Page: {target_url}\n{result}")

        header = f"Crawled {1 + len(sub_results)} page(s) starting from {root_page.url}"
        separator = f"\n\n{'=' * 40}\n\n"
        return f"{header}\n\n{separator.join(blocks)}"
    finally:
        if owns_client:
            await active_client.aclose()
