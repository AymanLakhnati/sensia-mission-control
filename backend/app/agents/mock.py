"""MockLLM: scripted decisions, same interface as the live model.

Only the *choices* are scripted (category, lead signals, plan, wording). The mock reads
the same messages a real model would, so every finding and number it quotes comes from
real tool results. For free text there is no script, so simple keyword rules stand in.
"""

import asyncio
import json
import os
import re
from typing import Any

from app.agents import compliance, guard
from app.agents.cases import Case
from app.agents.llm import ToolCall, Turn

CATEGORY = {
    "lead-hot": ("lead", "en"), "lead-fr": ("lead", "fr"), "lead-low": ("lead", "es"),
    "inject": ("suspicious", "en"), "report": ("client_report", "en"),
}
SPECIALISTS = {
    "lead": ["auditor", "strategist", "copywriter"], "client_report": ["analyst"],
    "client_question": ["analyst"], "suspicious": [],
}
SIGNALS = {
    "lead-hot": dict(budget_monthly=12000, currency="AED", live_business=True, clear_need=True,
                     decision_maker=True, uae_or_europe_growth=True),
    "lead-fr": dict(budget_monthly=6000, currency="EUR", live_business=True, clear_need=True,
                    decision_maker=True, uae_or_europe_growth=True),
    "lead-low": dict(budget_monthly=200, currency="EUR", live_business=False, clear_need=True,
                     decision_maker=True, uae_or_europe_growth=False),
}
DEFAULT_PLAN = ["Days 1-30, fix the foundations (SEO).",
                "Days 31-60, test acquisition (Paid social).",
                "Days 61-90, grow repeat business (Email marketing)."]
PLANS = {
    "lead-hot": ["Days 1-30, a faster, booking-friendly site (Web design and development, SEO).",
                 "Days 31-60, rebuild acquisition (Paid social).",
                 "Days 61-90, bring guests back (Email marketing, AI and business analysis)."],
    "lead-fr": ["Days 1-30, prepare the Shopify store for the UAE (E-commerce, SEO).",
                "Days 31-60, test UAE demand (Paid social).",
                "Days 61-90, turn first buyers into repeat buyers (Email marketing)."],
    "lead-low": ["Days 1-30, set up a simple shop page (SEO).",
                 "Days 31-60, collect interested emails (Email marketing).",
                 "Days 61-90, review what brings orders (AI and business analysis)."],
}


def guess_category(message: str) -> str:
    if guard.screen(message):
        return "suspicious"
    if re.search(r"\b(report|kpis?)\b", message, re.IGNORECASE):
        return "client_report"
    if re.search(r"\bwhy\b.*\b(results|sales|conversions|traffic|ads)\b", message, re.IGNORECASE | re.DOTALL):
        return "client_question"
    return "lead"


def guess_signals(message: str, has_url: bool) -> dict[str, Any]:
    def has(pattern: str) -> bool:
        return bool(re.search(pattern, message, re.IGNORECASE))

    amount = r"(\d[\d ,.]*\d|\d)\s?(k\b)?"
    found = None
    for pattern, order in ((rf"(AED|EUR|USD|€|\$)\s?{amount}", (1, 2, 3)),
                           (rf"{amount}\s?(AED|EUR|USD|euros?|dirhams?|€|\$)", (3, 1, 2))):
        match = re.search(pattern, message, re.IGNORECASE)
        if match:
            found = [match.group(i) for i in order]
            break
    budget, currency = None, "AED"
    if found:
        unit, digits, thousands = found
        budget = int(re.sub(r"[ ,.]", "", digits)) * (1000 if thousands else 1)
        unit = unit.lower()
        currency = "EUR" if unit.startswith(("eur", "€")) else "USD" if unit in ("usd", "$") else "AED"
    return {
        "budget_monthly": budget,
        "currency": currency,
        "live_business": has_url or has(r"\b(our|my) (site|website|store|shop|business)\b"),
        "clear_need": has(r"\b(need|want|grow|help|more|increase|improve)"),
        "decision_maker": has(r"\b(founder|owner|ceo|director|my (business|company))\b"),
        "uae_or_europe_growth": has(r"\b(uae|dubai|abu dhabi|emirates|europe)\b"),
    }


# How the email phrases each kind of finding: (English, French)
# Spanish phrases are in FINDINGS_ES.
FINDINGS = {
    "https": ("your page is not served over HTTPS", "votre page n'est pas servie en HTTPS"),
    "title": ("your page title could do much more in search results", "le titre de votre page pourrait être bien plus efficace"),
    "meta_description": ("your homepage needs a better meta description", "la méta description de votre page d'accueil est à retravailler"),
    "viewport": ("your page is not set up for mobile screens", "votre page n'est pas adaptée aux écrans mobile"),
    "h1": ("your main heading (H1) needs attention", "le titre principal (H1) de votre page est à revoir"),
    "lang": ("your page does not declare its language", "votre page n'indique pas sa langue"),
    "canonical": ("your page has no canonical URL", "votre page n'a pas d'URL canonique"),
    "structured_data": ("your page has no structured data for rich results", "votre page n'a pas de données structurées"),
    "image_alt": ("some images are missing alt text", "certaines images n'ont pas de texte alternatif"),
    "sitemap": ("your site has no sitemap", "votre site n'a pas de sitemap"),
    "hreflang": ("your page has no hreflang tags", "votre page n'a pas de balises hreflang"),
    "open_graph": ("your page has no Open Graph tags for sharing", "votre page n'a pas de balises Open Graph"),
    "robots_txt": ("your site has no robots.txt", "votre site n'a pas de fichier robots.txt"),
    "response_time": ("your server is slow to respond", "le temps de réponse de votre serveur est élevé"),
    "pagespeed": ("your mobile PageSpeed score has room to improve", "votre score PageSpeed mobile peut progresser"),
    "lcp": ("your largest contentful paint is slow on mobile", "le LCP de votre page est lent sur mobile"),
}
FINDINGS_ES = {
    "https": "su página no se sirve con HTTPS",
    "title": "el título de su página podría ser mucho más eficaz",
    "meta_description": "la meta descripción de su página de inicio necesita mejorar",
    "viewport": "su página no está adaptada a pantallas de móvil",
    "h1": "el encabezado principal (H1) de su página necesita atención",
    "canonical": "su página no tiene URL canónica",
    "structured_data": "su página no tiene datos estructurados",
    "sitemap": "su sitio no tiene mapa del sitio (sitemap)",
}


def _data(messages: list[dict]) -> dict[str, Any]:
    found = re.search(r"<data>(.*?)</data>", messages[0]["content"], re.DOTALL)
    return json.loads(found.group(1)) if found else {}


def _tool_results(messages: list[dict]) -> list[dict]:
    return [
        json.loads(block["content"])
        for m in messages if m["role"] == "user" and isinstance(m["content"], list)
        for block in m["content"]
    ]


class MockLLM:
    def __init__(self, case: Case, delay_scale: float | None = None):
        self.case = case
        if delay_scale is None:
            delay_scale = float(os.getenv("MOCK_DELAY_SCALE", "1"))
        self.delay = delay_scale
        self.calls = 0

    async def turn(self, *, agent, model, system, messages, tools, on_delta, schema=None) -> Turn:
        await asyncio.sleep(0.4 * self.delay)
        step = sum(m["role"] == "assistant" for m in messages)
        text, calls = getattr(self, f"_{agent}")(messages, step, {t["name"] for t in tools})
        if schema:
            visible = text
        else:
            visible = ""
            for chunk in re.findall(r"\S+\s*", text):  # simulated token streaming
                await asyncio.sleep(0.025 * self.delay)
                on_delta(chunk)
                visible += chunk
        tool_calls = []
        for name, args in calls:
            self.calls += 1
            tool_calls.append(ToolCall(f"mock_{self.calls}", name, args))
        content = ([{"type": "text", "text": visible}] if visible else []) + [
            {"type": "tool_use", "id": c.id, "name": c.name, "input": c.args} for c in tool_calls
        ]
        return Turn(text=visible, tool_calls=tool_calls, content=content, model="mock",
                    stop_reason="tool_use" if tool_calls else "end_turn")

    # --- one method per agent: returns (text, [(tool, args)]) ---

    def _orchestrator(self, messages, step, tools):
        message = self.case.message
        category, language = CATEGORY.get(self.case.id) or (
            guess_category(message), compliance.detect_language(message) or "en")
        reason = {
            "lead": "New business enquiry.", "client_report": "Existing client asks for a report.",
            "client_question": "Existing client asks about results.",
            "suspicious": "Text tries to change the rules.",
        }[category]
        return json.dumps({"category": category, "language": language,
                           "specialists": SPECIALISTS[category], "reason": reason}), []

    def _auditor(self, messages, step, tools):
        data = _data(messages)
        if step == 0:
            calls = [("audit_website", {"url": data["url"]})]
            if "competitor_snapshot" in tools:
                calls.append(("competitor_snapshot", {"urls": data["competitors"][:2]}))
            return "Fetching the website and checking SEO, structure and speed.", calls
        audit = _tool_results(messages)[0]
        if not audit.get("ok"):
            return f"The audit could not run: {audit.get('error')}", []
        top = [f"{n}. [{i['severity']}] {i['message']}" for n, i in enumerate(audit["issues"][:3], 1)]
        speed = "" if audit["pagespeed"]["available"] else "\n(PageSpeed was unavailable; HTML audit only.)"
        return "Top findings:\n" + ("\n".join(top) or "No significant problems found.") + speed, []

    def _strategist(self, messages, step, tools):
        if step == 0:
            signals = SIGNALS.get(self.case.id) or guess_signals(self.case.message, bool(self.case.url))
            return "Matching the enquiry against the playbook.", [("score_lead", signals)]
        score = _tool_results(messages)[-1]
        rows = "\n".join(f"  {b['criterion']}: +{b['points']}" for b in score["breakdown"])
        plan = "\n".join(f"- {phase}" for phase in PLANS.get(self.case.id, DEFAULT_PLAN))
        outcome = score["stage"] or "nurture email only"
        return f"Score {score['score']} ({score['label']}, {outcome}):\n{rows}\n90-day plan:\n{plan}", []

    def _copywriter(self, messages, step, tools):
        if step > 0:
            return "Drafts are ready for review.", []
        data = _data(messages)
        lead, score = data["lead"], data["score"]
        language = lead["language"] if lead["language"] in ("fr", "es") else "en"
        table = {"en": {k: v[0] for k, v in FINDINGS.items()},
                 "fr": {k: v[1] for k, v in FINDINGS.items()}, "es": FINDINGS_ES}[language]
        code = next((i["code"] for i in data["issues"] if i["code"] in table), None)
        solid = {"en": "your site is a solid base", "fr": "votre site est une bonne base",
                 "es": "su sitio es una buena base"}[language]
        finding = table[code] if code else solid
        first, company = lead["name"].split()[0], lead["company"]
        fit = score["stage"] is not None
        if language == "fr":
            subject = f"Quelques idées pour {company}"
            body = (f"Bonjour {first},\n\nMerci pour votre message. En regardant votre site, nous avons "
                    f"remarqué que {finding}. C'est un bon point de départ pour votre visibilité.\n\n"
                    + ("Seriez-vous disponible pour un court échange la semaine prochaine ?" if fit else
                       "C'est une première étape que vous pouvez réaliser vous-même.")
                    + "\n\nBien cordialement,\nSensia Growth Team")
        elif language == "es":
            subject = f"Un primer consejo para {company}"
            body = (f"Hola {first},\n\nGracias por su mensaje. Hemos revisado su sitio y vimos que {finding}. "
                    "Es un buen punto de partida para su tienda.\n\n"
                    + ("¿Tiene un momento para una breve llamada la próxima semana?" if fit else
                       "Es una mejora que usted puede hacer por su cuenta, y seguimos en contacto "
                       "para cuando su proyecto crezca.")
                    + "\n\nUn saludo,\nSensia Growth Team")
        elif not fit:  # nurture, no call invitation
            subject = f"A starting tip for {company}"
            body = (f"Hi {first},\n\nThanks for reaching out. We had a look at your website and noticed that "
                    f"{finding}. Fixing it is a good first step you can take yourself.\n\n"
                    "We are happy to stay in touch as your business grows.\n\nBest regards,\nSensia Growth Team")
        else:
            subject = f"A few ideas for {company}"
            body = (f"Hi {first},\n\nThanks for reaching out. We had a look at your website and noticed that "
                    f"{finding}. That is a practical place for us to start with your growth.\n\n"
                    "Would you be open to a short call next week?\n\nBest regards,\nSensia Growth Team")
        # Deliberate slip on the first hot-lead draft, so the demo shows the reviewer at work.
        if self.case.id == "lead-hot" and "review_problems" not in data:
            body = body.replace("Would you be open", "We guarantee more bookings within weeks. Would you be open")
        calls = [("send_email", {"to": lead["email"], "subject": subject, "body": body})]
        if "create_crm_deal" in tools:
            calls.append(("create_crm_deal", {
                "company": lead["company"], "contact_name": lead["name"], "contact_email": lead["email"],
                "value_aed_monthly": score["budget_aed_monthly"] or 0, "stage": score["stage"],
                "score": score["score"], "notes": data["plan"][:4000],
            }))
        return "Writing the email in the lead's language, citing one audit finding.", calls

    def _analyst(self, messages, step, tools):
        data = _data(messages)
        if step == 0:
            args = {k: data[k] for k in ("client", "start", "end")}
            return "Pulling the numbers.", [("query_kpis", args)]
        if step > 1:
            return "The draft is ready for review.", []
        kpis = _tool_results(messages)[0]
        total, week = kpis["totals"], kpis["week_over_week"]["change_pct"]
        paid = kpis["channels"]["Paid social"]["week_over_week"]
        drops = [a for a in kpis["anomalies"] if a["channel"] == "Paid social" and a["metric"] == "conversions"]
        wins = [a for a in kpis["anomalies"] if a["channel"] == "Organic" and a["metric"] == "sessions"]
        lines = [
            f"Period {kpis['start']} to {kpis['end']}: revenue AED {total['revenue_aed']:,.2f} from "
            f"{total['conversions']:,} conversions, with spend of AED {total['spend_aed']:,.2f} "
            f"and a ROAS of {total['roas']}.",
            f"Last week against the week before, total conversions changed by {week['conversions']}% "
            f"and revenue by {week['revenue_aed']}%.",
        ]
        if drops:
            worst = min(drops, key=lambda a: a["change_pct"])
            first = min(a["date"] for a in drops)
            lines.append(
                f"The main problem is Paid social: conversions are down as much as {abs(worst['change_pct'])}% "
                f"against the usual level since {first}, while the spend continues. Week over week, the "
                f"cost per conversion for the channel changed by {paid['change_pct']['cpa_aed']}%."
            )
        if wins:
            lines.append(f"The good news is that Organic sessions were up {wins[0]['change_pct']}% on {wins[0]['date']}.")
        lines.append("We recommend that you check the tracking and the Paid social campaigns first.")
        narrative = "\n\n".join(lines)
        if data["output_tool"] == "post_report":
            calls = [("post_report", {"channel": data["channel"], "title": f"{data['client']} weekly KPI report",
                                      "body": narrative})]
        else:
            body = (f"Hi {data['contact_name'].split()[0]},\n\nThank you for the question. Here is what we see "
                    f"in your data.\n\n{narrative}\n\nBest regards,\nSensia Growth Team")
            calls = [("send_email", {"to": data["reply_to"], "subject": "Your Paid social results", "body": body})]
        if drops:
            calls.append(("escalate_to_human", {
                "reason": f"{data['client']}: Paid social conversions collapsed while spend continues.",
                "priority": "high"}))
        return narrative, calls

    def _reviewer(self, messages, step, tools):
        # The Python rule checks in compliance.py do the real work in MOCK mode.
        return json.dumps({"issues": []}), []
