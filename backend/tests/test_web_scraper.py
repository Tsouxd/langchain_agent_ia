import httpx
import pytest

from app.infrastructure.langchain.tools_registry import (
    resolve_tools,
    web_crawl,
    web_scrape,
)
from app.infrastructure.langchain.web_scraper import (
    crawl_website,
    parse_html_document,
    scrape_url,
    validate_public_url,
)

_SAMPLE_HTML = """<!DOCTYPE html>
<html lang="fr">
<head>
  <title>
    Guide Scraping IA
  </title>
  <meta name="description" content="Article complet sur le scraping intelligent." />
  <meta name="author" content="Alice Dupont" />
  <meta property="article:published_time" content="2026-01-15T10:00:00Z" />
  <link rel="canonical" href="https://example.com/guide-scraping" />
  <script type="application/ld+json">
    {"@type": "Article", "headline": "Guide Scraping IA"}
  </script>
  <style>.hidden { display: none; }</style>
</head>
<body>
  <!-- layout comment should be ignored -->
  <nav>Menu Accueil Contact</nav>
  <main>
    <!-- section start -->
    <h1>Guide Scraping IA</h1>
    <p>Voici un <strong>article</strong> avec des <a href="/docs/intro">liens relatifs</a>.</p>
    <p>Ce paragraphe allonge suffisamment le contenu principal pour qu'il soit détecté comme zone principale de l'article sans bruit autour.</p>
    <blockquote>Citation importante</blockquote>
    <pre>print("hello")</pre>
    <ul>
      <li>Point un</li>
      <li>Point deux</li>
    </ul>
    <ol>
      <li>Etape A</li>
      <li>Etape B</li>
    </ol>
    <table class="pricing">
      <tr><th>Plan</th><th>Prix</th></tr>
      <tr><td>Pro</td><td>29€</td></tr>
    </table>
    <div style="display: none">Texte caché à ignorer</div>
    <span aria-hidden="true">Icône invisible</span>
  </main>
  <footer>Copyright 2026</footer>
  <script>console.log("tracking noise");</script>
</body>
</html>
"""


def test_parse_html_extracts_metadata_markdown_tables_and_strips_noise() -> None:
    page = parse_html_document(_SAMPLE_HTML, url="https://example.com/blog/post")

    assert page.title == "Guide Scraping IA"
    assert page.description == "Article complet sur le scraping intelligent."
    assert page.author == "Alice Dupont"
    assert page.published_at == "2026-01-15T10:00:00Z"
    assert page.language == "fr"
    assert page.canonical_url == "https://example.com/guide-scraping"
    assert page.json_ld == [{"@type": "Article", "headline": "Guide Scraping IA"}]

    rendered = page.format_for_llm(include_links=True, include_tables=True)
    assert "# Guide Scraping IA" in rendered
    assert "[liens relatifs](https://example.com/docs/intro)" in rendered
    assert "> Citation importante" in rendered
    assert '```\nprint("hello")\n```' in rendered
    assert "- Point un" in rendered
    assert "1. Etape A" in rendered
    assert "| Plan | Prix |" in rendered
    assert "| Pro | 29€ |" in rendered
    assert "tracking noise" not in rendered
    assert "Menu Accueil Contact" not in rendered
    assert "Copyright 2026" not in rendered
    assert "Texte caché à ignorer" not in rendered
    assert "Icône invisible" not in rendered
    assert "comment should be ignored" not in rendered
    assert "section start" not in rendered


def test_parse_html_with_css_selector_and_missing_selector_message() -> None:
    page = parse_html_document(
        _SAMPLE_HTML,
        url="https://example.com/blog/post",
        css_selector="table.pricing",
    )
    assert "| Plan | Prix |" in page.content_markdown
    assert "Point un" not in page.content_markdown

    empty_page = parse_html_document(
        _SAMPLE_HTML,
        url="https://example.com/blog/post",
        css_selector=".does-not-exist",
    )
    assert "[No elements matched CSS selector: .does-not-exist]" in empty_page.content_markdown


def test_format_for_llm_preserves_requested_tables_and_links_when_content_truncated() -> None:
    long_paragraphs = "".join(f"<p>Paragraphe {i} {'contenu ' * 30}</p>" for i in range(15))
    html = f"""
    <html>
      <head><title>Long Page</title></head>
      <body>
        <main>
          {long_paragraphs}
          <table><tr><th>Col</th></tr><tr><td>Val</td></tr></table>
          <a href="/next">Suite</a>
        </main>
      </body>
    </html>
    """
    page = parse_html_document(html, url="https://example.com/long")
    rendered = page.format_for_llm(max_chars=700, include_links=True, include_tables=True)

    assert len(rendered) <= 700
    assert "[... truncated]" in rendered
    assert "## Extracted Tables" in rendered
    assert "| Val |" in rendered
    assert "## Extracted Links" in rendered
    assert "https://example.com/next" in rendered


@pytest.mark.parametrize(
    "bad_url",
    [
        "ftp://example.com/file",
        "http://localhost:8000/admin",
        "http://127.0.0.1/secret",
        "http://0.0.0.0:8000/",
        "http://100.64.0.1/internal",
        "http://169.254.169.254/latest/meta-data/",
        "http://192.168.1.10/",
        "https://service.internal/api",
    ],
)
def test_validate_public_url_blocks_ssrf_and_invalid_schemes(bad_url: str) -> None:
    with pytest.raises(ValueError):
        validate_public_url(bad_url)


@pytest.mark.asyncio
async def test_scrape_url_blocks_redirect_to_private_ip() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://example.com/redirect":
            return httpx.Response(302, headers={"location": "http://127.0.0.1/admin"})
        return httpx.Response(200, text="should never be reached")

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, follow_redirects=True) as client:
        with pytest.raises(ValueError, match="Blocked private or reserved IP"):
            await scrape_url("https://example.com/redirect", client=client)


@pytest.mark.asyncio
async def test_scrape_url_and_crawl_website_with_mock_transport() -> None:
    pages = {
        "https://example.com/": (
            200,
            {"content-type": "text/html; charset=utf-8"},
            """<html><head><title>Home</title></head><body>
            <a href="/docs/a">Docs A</a>
            <a href="/blog/b">Blog B</a>
            <a href="https://external.org/other">External</a>
            </body></html>""",
        ),
        "https://example.com/docs/a": (
            200,
            {"content-type": "text/html; charset=utf-8"},
            "<html><head><title>Docs A</title></head><body><main><p>Documentation page A content.</p></main></body></html>",
        ),
        "https://example.com/blog/b": (
            200,
            {"content-type": "text/html; charset=utf-8"},
            "<html><head><title>Blog B</title></head><body><main><p>Blog post B content.</p></main></body></html>",
        ),
        "https://example.com/data.json": (
            200,
            {"content-type": "application/json"},
            '{"status":"ok","items":[1,2,3]}',
        ),
        "https://example.com/notes.txt": (
            200,
            {"content-type": "text/plain; charset=utf-8"},
            "Plain text payload",
        ),
    }
    requested_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        entry = pages.get(str(request.url))
        if entry is None:
            return httpx.Response(404, text="Not Found")
        status, headers, body = entry
        return httpx.Response(status, headers=headers, text=body)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        json_page = await scrape_url("https://example.com/data.json", client=client)
        assert '"status": "ok"' in json_page.content_markdown

        txt_page = await scrape_url("https://example.com/notes.txt", client=client)
        assert txt_page.content_markdown == "Plain text payload"

        requested_urls.clear()
        crawled = await crawl_website(
            "https://example.com/",
            max_pages=3,
            url_filter="docs",
            client=client,
        )
        assert "Crawled 2 page(s)" in crawled
        assert "Documentation page A content." in crawled
        assert "Blog post B content." not in crawled
        assert requested_urls == ["https://example.com/", "https://example.com/docs/a"]


@pytest.mark.asyncio
async def test_langchain_web_scrape_and_web_crawl_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    sample_page = parse_html_document(_SAMPLE_HTML, url="https://example.com/blog/post")

    async def fake_scrape_url(url: str, *, css_selector: str | None = None):
        if "blocked" in url:
            raise ValueError("Blocked URL host")
        return parse_html_document(_SAMPLE_HTML, url=url, css_selector=css_selector)

    async def fake_crawl_website(
        start_url: str,
        *,
        max_pages: int = 3,
        url_filter: str | None = None,
        max_chars_per_page: int = 3000,
    ) -> str:
        return f"Crawled {max_pages} from {start_url} (filter={url_filter}, chars={max_chars_per_page})"

    monkeypatch.setattr("app.infrastructure.langchain.tools_registry.scrape_url", fake_scrape_url)
    monkeypatch.setattr("app.infrastructure.langchain.tools_registry.crawl_website", fake_crawl_website)

    scrape_out = await web_scrape.ainvoke(
        {
            "url": sample_page.url,
            "css_selector": "table.pricing",
            "extract_links": True,
            "extract_tables": True,
            "max_chars": 4000,
        }
    )
    assert "# Scraped Page: https://example.com/blog/post" in scrape_out
    assert "| Plan | Prix |" in scrape_out
    assert "https://example.com/docs/intro" in scrape_out

    scrape_err = await web_scrape.ainvoke({"url": "https://blocked.local"})
    assert scrape_err.startswith("Scraping error:")

    crawl_out = await web_crawl.ainvoke(
        {
            "start_url": "https://example.com/",
            "max_pages": 4,
            "url_filter": "docs",
            "max_chars_per_page": 2500,
        }
    )
    assert crawl_out == "Crawled 4 from https://example.com/ (filter=docs, chars=2500)"


def test_resolve_tools_maps_legacy_web_fetch_to_web_scrape() -> None:
    tools = resolve_tools(["web_fetch", "web_crawl"])
    assert [t.name for t in tools] == ["web_scrape", "web_crawl"]
