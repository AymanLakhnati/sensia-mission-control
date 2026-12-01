"""MockLLM: scripted decisions, same interface as the live model.

Only the *choices* are scripted (category, lead signals, plan, wording). The mock reads
the same messages a real model would, so every finding and number it quotes comes from
real tool results.
"""

import asyncio
import json
import os
import re
from typing import Any

from app.agents.cases import Case
from app.agents.llm import ToolCall, Turn

CATEGORY = {
    "lead-hot": ("lead", "en"), "lead-warm-fr": ("lead", "fr"), "lead-lowbudget": ("lead", "en"),
    "client-report": ("client_report", "en"), "client-question": ("client_question", "en"),
    "suspicious": ("suspicious", "en"),
}
SPECIALISTS = {
    "lead": ["auditor", "strategist", "copywriter"], "client_report": ["analyst"],
    "client_question": ["analyst"], "suspicious": [],
}
SIGNALS = {
    "lead-hot": dict(budget_aed_monthly=15000, live_business=True, clear_need=True,
                     decision_maker=True, uae_or_europe_growth=True),
    "lead-warm-fr": dict(budget_aed_monthly=5000, live_business=True, clear_need=False,
                         decision_maker=False, uae_or_europe_growth=True),
    "lead-lowbudget": dict(budget_aed_monthly=1500, live_business=True, clear_need=True,
                           decision_maker=True, uae_or_europe_growth=False),
}
PLANS = {
    "lead-hot": ["Days 1-30, fix the foundations (Web design and development, SEO).",
                 "Days 31-60, rebuild acquisition (Paid social, E-commerce).",
                 "Days 61-90, grow repeat orders (Email marketing, AI and business analysis)."],
    "lead-warm-fr": ["Days 1-30, technical and content basics (SEO).",
                     "Days 31-60, test European demand (Paid social).",
                     "Days 61-90, turn visitors into customers (Email marketing)."],
    "lead-lowbudget": ["Days 1-30, tidy the basics (SEO).",
                       "Days 31-60, collect customer emails (Email marketing).",
                       "Days 61-90, review what brings orders (AI and business analysis)."],
}
# How the email phrases each kind of finding: (English, French)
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
        category, language = CATEGORY.get(self.case.id, ("lead", "en"))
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
            return "Matching the enquiry against the playbook.", [("score_lead", SIGNALS[self.case.id])]
        score = _tool_results(messages)[-1]
        rows = "\n".join(f"  {b['criterion']}: +{b['points']}" for b in score["breakdown"])
        plan = "\n".join(f"- {phase}" for phase in PLANS[self.case.id])
        outcome = score["stage"] or "nurture email only"
        return f"Score {score['score']} ({score['label']}, {outcome}):\n{rows}\n90-day plan:\n{plan}", []

    def _copywriter(self, messages, step, tools):
        if step > 0:
            return "Drafts are ready for review.", []
        data = _data(messages)
        lead, score = data["lead"], data["score"]
        french = lead["language"] == "fr"
        code = next((i["code"] for i in data["issues"] if i["code"] in FINDINGS), None)
        finding = FINDINGS[code][1 if french else 0] if code else (
            "votre site est une bonne base" if french else "your site is a solid base")
        first = lead["name"].split()[0]
        if french:
            subject = f"Quelques idées pour {lead['company']}"
            body = (f"Bonjour {first},\n\nMerci pour votre message. En regardant votre site, nous avons "
                    f"remarqué que {finding}. C'est un bon point de départ pour développer votre visibilité "
                    "en Europe.\n\nSeriez-vous disponible pour un court échange la semaine prochaine ?\n\n"
                    "Bien cordialement,\nSensia Growth Team")
        elif score["stage"] is None:  # not a fit: nurture, no call invitation
            subject = f"A starting tip for {lead['company']}"
            body = (f"Hi {first},\n\nThanks for reaching out. We had a look at your website and noticed that "
                    f"{finding}. Fixing it is a good first step you can take yourself.\n\n"
                    "We are happy to stay in touch as your business grows.\n\nBest regards,\nSensia Growth Team")
        else:
            subject = f"A few ideas for {lead['company']}"
            body = (f"Hi {first},\n\nThanks for reaching out. We had a look at your website and noticed that "
                    f"{finding}. That is a practical place for us to start with your growth.\n\n"
                    "Would you be open to a short call next week?\n\nBest regards,\nSensia Growth Team")
        # Deliberate slip on the first hot-lead draft, so the demo shows the reviewer at work.
        if self.case.id == "lead-hot" and "review_problems" not in data:
            body = body.replace("Would you be open", "We guarantee more sales within weeks. Would you be open")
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
            calls = [("post_report", {"channel": data["channel"], "title": f"{data['client']} performance report",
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
