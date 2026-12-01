"""Rule checks on drafted writes. Plain Python, so they behave the same in MOCK and LIVE.

The reviewer model can add issues on top; it can never remove one found here.
"""

import re
from typing import Any

BASE_RISK = {"send_email": 30, "create_crm_deal": 15, "post_report": 20}
RISK_PER_ISSUE = 25
SIGNATURE = "Sensia Growth Team"

MONEY = re.compile(
    r"(?:\b(?:AED|USD|EUR|GBP)|[$€£])\s?\d|\d\s?(?:AED\b|USD\b|EUR\b|GBP\b|dirhams?\b|euros?\b|[$€£])", re.IGNORECASE
)
GUARANTEE = re.compile(r"guarant|garant[ií]|we promise|te prometemos|nous promettons|assured results", re.IGNORECASE)
NUMBER = re.compile(r"(\d+(?:,\d{3})*(?:\.\d+)?)(\s?[kKM]\b)?")
ALWAYS_ALLOWED = set(range(0, 32)) | {90, 100, 2025, 2026, 2027}  # counts, days, years

STOPWORDS = {
    "en": {"the", "and", "your", "you", "we", "is", "of", "to", "for", "with", "our"},
    "fr": {"le", "la", "les", "et", "votre", "vous", "nous", "est", "de", "des", "pour", "avec"},
    "es": {"el", "los", "y", "su", "usted", "es", "para", "con", "que", "una", "por", "hola", "gracias"},
}

# Words that show an email really refers to a finding of that kind (English, French, Spanish).
FINDING_WORDS = {
    "https": ("https",), "title": ("title", "titre", "título"),
    "meta_description": ("meta description", "méta description", "méta-description", "meta descripción", "metadescripción"),
    "viewport": ("viewport", "mobile", "móvil"), "h1": ("h1", "heading", "titre principal", "encabezado"),
    "lang": ("language", "langue"), "hreflang": ("hreflang",), "canonical": ("canonical", "canonique", "canónica"),
    "open_graph": ("open graph",), "structured_data": ("structured data", "données structurées", "datos estructurados", "json-ld"),
    "image_alt": ("alt text", "texte alternatif", "attribut alt"), "robots_txt": ("robots.txt",),
    "sitemap": ("sitemap", "plan de site", "mapa del sitio"), "response_time": ("respond", "réponse"),
    "html_weight": ("html",), "pagespeed": ("pagespeed", "performance"),
    "lcp": ("largest contentful", "lcp"), "cls": ("layout shift", "cls"), "tbt": ("blocking", "bloqu"),
}


def detect_language(text: str) -> str | None:
    if re.search(r"[؀-ۿ]{3,}", text):
        return "ar"
    words = re.findall(r"[a-zàâçéèêëîïôûùü]+", text.lower())
    counts = {lang: sum(w in stop for w in words) for lang, stop in STOPWORDS.items()}
    best = max(counts, key=counts.get)
    return best if counts[best] else None


def known_numbers(data: Any) -> set[float]:
    """Every number that appears anywhere in the tool outputs."""
    found: set[float] = set()
    if isinstance(data, dict):
        for value in data.values():
            found |= known_numbers(value)
    elif isinstance(data, list):
        for item in data:
            found |= known_numbers(item)
    elif isinstance(data, (int, float)) and not isinstance(data, bool):
        found.add(abs(float(data)))
    elif isinstance(data, str):
        found |= {float(n.replace(",", "")) for n, _ in NUMBER.findall(data)}
    return found


def untraceable_numbers(text: str, known: set[float]) -> list[str]:
    """Numbers in the text that no tool produced."""
    text = re.sub(r"\d{4}-\d{2}-\d{2}", " ", text)  # ISO dates
    missing = []
    for raw, suffix in NUMBER.findall(text):
        value = float(raw.replace(",", ""))
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        scale = {"k": 1_000, "m": 1_000_000}.get(suffix.strip().lower(), 1)
        if scale == 1 and value in ALWAYS_ALLOWED:
            continue
        if not any(round(k / scale, decimals) == value for k in known):
            missing.append(raw + suffix)
    return missing


def check_draft(tool: str, args: dict[str, Any], expected: dict[str, Any]) -> list[str]:
    """Return the rule violations in one draft.

    expected holds the trusted facts: kind ('outreach' or 'report'), recipient, channel,
    language, evidence (tool outputs), issue_codes, company, score, stage, budget.
    """
    issues: list[str] = []

    if tool == "create_crm_deal":
        wanted = {
            "contact_email": expected["recipient"], "company": expected["company"],
            "score": expected["score"], "stage": expected["stage"],
            "value_aed_monthly": expected["budget"] or 0,
        }
        for name, value in wanted.items():
            if str(args.get(name)).lower() != str(value).lower():
                issues.append(f"Deal {name} is {args.get(name)!r} but should be {value!r}.")
        return issues

    body = f"{args.get('subject', args.get('title', ''))}\n{args.get('body', '')}"
    if tool == "send_email" and args.get("to", "").lower() != expected["recipient"].lower():
        issues.append(f"Wrong recipient: {args.get('to')}.")
    if tool == "post_report" and args.get("channel") != expected["channel"]:
        issues.append(f"Wrong channel: {args.get('channel')}.")
    if tool == "send_email" and SIGNATURE not in args.get("body", ""):
        issues.append(f"Not signed '{SIGNATURE}'.")

    language = detect_language(args.get("body", ""))
    if expected["language"] in STOPWORDS.keys() | {"ar"} and language != expected["language"]:
        issues.append(f"Written in '{language}', expected '{expected['language']}'.")
    if GUARANTEE.search(body):
        issues.append("Contains a guarantee or promise.")
    if expected["kind"] == "outreach":
        if MONEY.search(body):
            issues.append("States a price or amount of money.")
        words = [w for code in expected["issue_codes"] for w in FINDING_WORDS.get(code, ())]
        if words and not any(w in body.lower() for w in words):
            issues.append("Does not cite a finding from the website audit.")

    missing = untraceable_numbers(body, known_numbers(expected["evidence"]))
    if missing:
        issues.append(f"Numbers not found in any tool output: {', '.join(missing)}.")
    return issues


def verdict(tool: str, issues: list[str]) -> dict[str, Any]:
    return {
        "verdict": "fail" if issues else "pass",
        "risk_score": min(100, BASE_RISK.get(tool, 30) + RISK_PER_ISSUE * len(issues)),
        "issues": issues,
    }
