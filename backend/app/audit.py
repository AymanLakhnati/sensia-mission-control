"""Website audit: parse the real HTML, add PageSpeed data, rank the problems."""

import json
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from app import net, pagespeed

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
PLATFORM_MARKERS = {
    "Shopify": ("cdn.shopify.com", "shopify.theme"),
    "WordPress": ("/wp-content/", "/wp-includes/", 'content="wordpress'),
    "Wix": ("static.wixstatic.com", 'content="wix.com'),
    "Webflow": ("data-wf-page", 'content="webflow'),
    "Next.js": ("/_next/static", "__next_data__"),
}


def detect_platform(html: str) -> str | None:
    lowered = html.lower()
    for platform, markers in PLATFORM_MARKERS.items():
        if any(marker in lowered for marker in markers):
            return platform
    return None


def _jsonld_types(soup: BeautifulSoup) -> list[str]:
    found: set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, list):
            for item in node:
                walk(item)
        elif isinstance(node, dict):
            kind = node.get("@type")
            found.update(str(k) for k in (kind if isinstance(kind, list) else [kind]) if k)
            for value in node.values():
                walk(value)

    for script in soup.find_all("script", type="application/ld+json"):
        try:
            walk(json.loads(script.get_text()))
        except (json.JSONDecodeError, RecursionError):
            continue
    return sorted(found)


def parse_html(html: str, base_url: str) -> dict[str, Any]:
    """Pull SEO and quality facts out of one HTML document."""
    soup = BeautifulSoup(html, "html.parser")

    def meta(attr: str, value: str) -> str:
        tag = soup.find("meta", attrs={attr: value})
        return (tag.get("content") or "").strip() if tag else ""

    def link_tags(rel: str) -> list:
        return [t for t in soup.find_all("link") if rel in (t.get("rel") or [])]

    title = soup.title.get_text(strip=True) if soup.title else ""
    description = meta("name", "description")
    canonical = link_tags("canonical")
    images = soup.find_all("img")

    host = urlsplit(base_url).hostname
    internal = external = 0
    for anchor in soup.find_all("a", href=True):
        target = urlsplit(urljoin(base_url, anchor["href"]))
        if target.scheme not in ("http", "https"):
            continue
        if target.hostname == host:
            internal += 1
        else:
            external += 1

    return {
        "title": title,
        "title_length": len(title),
        "meta_description": description,
        "meta_description_length": len(description),
        "h1s": [h.get_text(" ", strip=True) for h in soup.find_all("h1")],
        "lang": soup.html.get("lang") if soup.html else None,
        "hreflang": [t["hreflang"] for t in link_tags("alternate") if t.get("hreflang")],
        "canonical": canonical[0].get("href") if canonical else None,
        "viewport": meta("name", "viewport") or None,
        "open_graph": {
            t["property"]: t.get("content", "")
            for t in soup.find_all("meta", property=True)
            if t["property"].startswith("og:")
        },
        "jsonld_types": _jsonld_types(soup),
        "images_total": len(images),
        # alt="" is valid for decorative images, so only a missing attribute counts.
        "images_missing_alt": sum(1 for img in images if not img.has_attr("alt")),
        "links_internal": internal,
        "links_external": external,
        "platform": detect_platform(html),
    }


def _exists(url: str, must_contain: tuple[str, ...]) -> bool:
    try:
        page = net.safe_get(url, timeout=10)
    except (httpx.HTTPError, net.UnsafeURLError):
        return False
    text = page.text.lower()
    # Some sites answer 200 with an HTML "not found" page, so check the content too.
    return page.status == 200 and any(marker in text for marker in must_contain)


def find_favicon(html: str, page_url: str) -> str | None:
    """The declared icon, else /favicon.ico, and only if it really is an image."""
    soup = BeautifulSoup(html, "html.parser")
    declared = next(
        (t["href"] for t in soup.find_all("link", href=True) if "icon" in (t.get("rel") or [])), None
    )
    url = urljoin(page_url, declared or "/favicon.ico")
    try:
        icon = net.safe_get(url, timeout=8)
    except (httpx.HTTPError, net.UnsafeURLError):
        return None
    is_image = icon.headers.get("content-type", "").startswith("image/")
    return icon.url if icon.status == 200 and is_image else None


def rank_issues(facts: dict[str, Any], psi: dict[str, Any]) -> list[dict[str, str]]:
    """Turn facts into plain-English issues, most serious first."""
    issues: list[dict[str, str]] = []

    def add(severity: str, code: str, message: str) -> None:
        issues.append({"severity": severity, "code": code, "message": message})

    if not facts["https"]:
        add("high", "https", "The page is not served over HTTPS.")
    if not facts["title"]:
        add("high", "title", "The page has no title, so search results have nothing to show.")
    elif not 30 <= facts["title_length"] <= 60:
        add("medium", "title", f"Title is {facts['title_length']} characters; aim for 30 to 60.")
    if not facts["meta_description"]:
        add("high", "meta_description", "No meta description, so Google writes its own snippet.")
    elif not 70 <= facts["meta_description_length"] <= 160:
        add("low", "meta_description", f"Meta description is {facts['meta_description_length']} characters; aim for 70 to 160.")
    if not facts["viewport"]:
        add("high", "viewport", "No viewport tag, so the page will not scale properly on phones.")
    if not facts["h1s"]:
        add("medium", "h1", "No H1 heading.")
    elif len(facts["h1s"]) > 1:
        add("low", "h1", f"{len(facts['h1s'])} H1 headings; one is clearer.")
    if not facts["lang"]:
        add("medium", "lang", "The <html> tag declares no language.")
    if not facts["hreflang"]:
        add("low", "hreflang", "No hreflang tags; relevant if the site targets several languages or countries.")
    if not facts["canonical"]:
        add("medium", "canonical", "No canonical URL, which risks duplicate-content confusion.")
    if not facts["open_graph"]:
        add("low", "open_graph", "No Open Graph tags, so shared links look plain on social media.")
    if not facts["jsonld_types"]:
        add("medium", "structured_data", "No structured data (JSON-LD), so no rich results.")
    if facts["images_missing_alt"]:
        add("medium", "image_alt", f"{facts['images_missing_alt']} of {facts['images_total']} images have no alt text.")
    if not facts["robots_txt"]:
        add("low", "robots_txt", "No robots.txt found.")
    if not facts["sitemap_xml"]:
        add("medium", "sitemap", "No sitemap.xml found.")
    if facts["response_ms"] > 1500:
        add("medium", "response_time", f"The server took {facts['response_ms']} ms to respond.")
    if facts["html_kb"] > 500:
        add("low", "html_weight", f"The HTML alone is {facts['html_kb']} KB.")

    for name, score in psi.get("scores", {}).items():
        if score is not None and score < 90:
            add("high" if score < 50 else "medium", "pagespeed", f"PageSpeed mobile {name} score is {score}/100.")
    vitals = psi.get("vitals", {})
    # Google's "good" thresholds: LCP 2.5 s, CLS 0.1, TBT 200 ms.
    if (vitals.get("lcp_ms") or 0) > 2500:
        add("high", "lcp", f"Largest Contentful Paint is {vitals['lcp_ms'] / 1000:.1f} s (good is under 2.5 s).")
    if (vitals.get("cls") or 0) > 0.1:
        add("medium", "cls", f"Layout shifts while loading (CLS {vitals['cls']:.2f}; good is under 0.1).")
    if (vitals.get("tbt_ms") or 0) > 200:
        add("medium", "tbt", f"Scripts block the page for {vitals['tbt_ms']} ms (good is under 200 ms).")

    return sorted(issues, key=lambda issue: SEVERITY_ORDER[issue["severity"]])


def audit_website(url: str) -> dict[str, Any]:
    """Fetch and audit one page. Failures come back as data, so an agent can react."""
    if "://" not in url:
        url = f"https://{url}"
    try:
        page = net.safe_get(url)
    except (httpx.HTTPError, net.UnsafeURLError) as exc:
        return {"ok": False, "url": url, "error": f"{type(exc).__name__}: {exc}"}
    if page.status >= 400:
        return {"ok": False, "url": url, "error": f"the site answered HTTP {page.status}"}

    root = urljoin(page.url, "/")
    facts = parse_html(page.text, page.url)
    facts.update(
        https=page.url.startswith("https://"),
        favicon=find_favicon(page.text, page.url),
        response_ms=page.elapsed_ms,
        html_kb=round(page.size_bytes / 1024, 1),
        robots_txt=_exists(urljoin(root, "robots.txt"), ("user-agent", "sitemap:")),
        sitemap_xml=_exists(urljoin(root, "sitemap.xml"), ("<urlset", "<sitemapindex")),
    )
    psi = pagespeed.run_pagespeed(page.url)
    return {
        "ok": True,
        "url": url,
        "final_url": page.url,
        "status": page.status,
        "html": facts,
        "pagespeed": psi,
        "issues": rank_issues(facts, psi),
    }
