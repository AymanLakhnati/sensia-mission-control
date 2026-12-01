import httpx
import pytest
import respx

from app import audit, net, pagespeed


def test_html_parsing(sample_html):
    facts = audit.parse_html(sample_html, "https://shop.example.com/")
    assert facts["title"] == "Demo Furniture Store"
    assert facts["title_length"] == 20
    assert facts["h1s"] == ["Sofas", "Tables"]
    assert facts["lang"] == "en"
    assert facts["hreflang"] == ["en", "ar"]
    assert facts["canonical"] == "https://shop.example.com/"
    assert facts["open_graph"] == {"og:title": "Demo Furniture"}
    assert facts["jsonld_types"] == ["Organization", "WebSite"]
    assert (facts["images_total"], facts["images_missing_alt"]) == (3, 1)
    assert (facts["links_internal"], facts["links_external"]) == (2, 1)
    assert facts["platform"] == "Shopify"


def test_psi_parsing(psi_json):
    result = pagespeed.parse_psi(psi_json)
    assert result["scores"] == {
        "performance": 42, "seo": 92, "accessibility": 78, "best-practices": None}
    assert result["vitals"] == {"lcp_ms": 4124, "cls": 0.234, "tbt_ms": 150}
    assert result["page_weight_kb"] == 2000


@respx.mock
def test_full_audit_ranks_issues_and_caches_psi(sample_html, psi_json):
    respx.get("https://shop.example.com/").respond(200, text=sample_html)
    respx.get("https://shop.example.com/robots.txt").respond(200, text="User-agent: *")
    respx.get("https://shop.example.com/sitemap.xml").respond(404)
    respx.get("https://shop.example.com/favicon.ico").respond(200, headers={"content-type": "image/x-icon"})
    psi = respx.get(url__startswith=pagespeed.API_URL).respond(200, json=psi_json)

    result = audit.audit_website("https://shop.example.com/")
    assert result["ok"] and result["html"]["robots_txt"] and not result["html"]["sitemap_xml"]
    assert result["html"]["favicon"] == "https://shop.example.com/favicon.ico"
    severities = [i["severity"] for i in result["issues"]]
    assert severities == sorted(severities, key=audit.SEVERITY_ORDER.get)
    assert any("Largest Contentful Paint" in i["message"] for i in result["issues"])

    assert audit.audit_website("https://shop.example.com/")["pagespeed"]["cached"] is True
    assert psi.call_count == 1


@respx.mock
def test_audit_survives_psi_failure(sample_html):
    respx.get("https://shop.example.com/").respond(200, text=sample_html)
    respx.get(url__startswith="https://shop.example.com/").respond(404)
    respx.get(url__startswith=pagespeed.API_URL).mock(side_effect=httpx.ReadTimeout("slow"))
    result = audit.audit_website("https://shop.example.com/")
    assert result["ok"] and result["issues"]
    assert result["pagespeed"]["available"] is False


@pytest.mark.parametrize("url", [
    "file:///etc/passwd",
    "ftp://example.com/x",
    "http://127.0.0.1/",
    "http://localhost:8000/",
    "http://intranet.test/",
    "http://169.254.169.254/latest/meta-data/",
    "http://192.168.1.1/",
    "http://[::1]/",
    "http://[::ffff:127.0.0.1]/",
    "http://0.0.0.0/",
    "https://user:pass@example.com/",
])
def test_ssrf_guard_blocks(url):
    with pytest.raises(net.UnsafeURLError):
        net.check_url(url)


def test_ssrf_guard_allows_public():
    assert net.check_url("https://example.com/") == "https://example.com/"


@respx.mock
def test_ssrf_guard_checks_redirects():
    respx.get("https://example.com/").respond(302, headers={"location": "http://127.0.0.1/admin"})
    internal = respx.get("http://127.0.0.1/admin").respond(200)
    with pytest.raises(net.UnsafeURLError):
        net.safe_get("https://example.com/")
    assert not internal.called
