# Sensia Mission Control

**Agents that do the work. Humans who stay in control.**

A multi-agent growth operations platform: it triages inbound requests, audits websites, scores
leads, drafts outreach and writes client reports. Nothing is sent or saved until a person approves it.

> Independent demo project, not affiliated with or endorsed by any agency.
> All companies, people and numbers in the seed data are invented.

![Mission page](docs/screenshots/mission.png)

## Architecture

```mermaid
flowchart LR
    UI["Next.js UI<br/>:3000"] -->|REST| API["FastAPI<br/>:8000"]
    API --> ORC["Orchestrator<br/>classify and plan"]
    ORC -->|lead| AUD[Auditor] --> STR[Strategist] --> COP[Copywriter]
    ORC -->|report or question| ANA[Analyst]
    ORC -->|suspicious| HUM((Human))
    AUD & STR & COP & ANA --> TOOLS["Tool registry<br/>read / write / escalate"]
    COP & ANA --> REV["Reviewer<br/>compliance"]
    REV --> GATE{{Approval gate}}
    HUM -->|approve or reject| GATE
    GATE -->|approved only| EXE["Executor<br/>idempotent"]
    TOOLS --> DB[("SQLite<br/>runs, events, approvals,<br/>append-only audit log")]
    EXE --> DB
    API -.->|server-sent events| UI
```

No agent framework: the tool loop is [`agents/loop.py`](backend/app/agents/loop.py) and the flows are
[`agents/engine.py`](backend/app/agents/engine.py).

## Features

- **Agent team:** orchestrator, auditor, strategist, copywriter, analyst and reviewer.
- **Real website audit:** HTML, SEO and structure checks, platform detection, Google PageSpeed
  Insights (shown as "n/a" when Google rate-limits keyless requests).
- **Numbers from code, not from a model:** lead scores, KPIs, CPA, ROAS and z-score anomalies are Python.
- **Live UI:** agent graph, streaming trace, audit gauges, lead score card.
- **Approval queue:** email, CRM and report previews, inline email editing, keyboard shortcuts.
- **Reports, evals and audit pages.**
- **Two modes:** MOCK (no key; scripted decisions, real tools, gate, audit and streaming) and LIVE (Claude).

![Reports](docs/screenshots/reports.png)
![Approvals](docs/screenshots/approvals.png)

## Why approval gates

A model can be wrong, and text it reads can try to steer it. So the safety property does not depend
on the model behaving:

- Agents call `run_tool`. A write tool **only creates a proposal**; there is no code path from an agent to a side effect.
- `execute_write` re-reads the approval from the database, so a forged object cannot pass.
- The write and the status change share one transaction: a double click or retry writes once.
- A decision is made once (`rejected`, `executed` and `failed` are terminal). A second decision gets HTTP 409 and is logged.

## Security layers

| Risk | What is done | Limit |
|---|---|---|
| Prompt injection | Pattern screen before any model; input wrapped in `<request>` tags; fixed tools per flow; recipient check; human approval | The screen can be evaded; the gate is the real protection |
| SSRF | http(s) only; every resolved address must be public; each redirect re-checked; size cap | DNS rebinding is not fully covered |
| Secrets | `.env` is git-ignored; the key stays server-side | No secret manager |
| Personal data | Stored only in local SQLite; "sending" records to a local outbox | No retention policy, redaction or encryption. LIVE mode sends request text to the Claude API |
| Output rules | No prices or guarantees in outreach; report numbers must appear in tool output | It checks a number exists, not that it is labelled correctly |

There is **no authentication**: this runs on one machine, and the approver name is self-declared.

## Evaluation

Five demo cases, each with `must_call`, `must_queue` and `never_call` rules plus outcome, language and
score checks ([`app/evals.py`](backend/app/evals.py)). The same rules drive the Evals page, CI and the CLI.

| | Result |
|---|---|
| Eval suite, MOCK mode | 5/5 cases, 67/67 checks ([report](backend/evals/report.json)) |
| Backend tests | 100 passing (no API key, mocked network) |
| Frontend tests | 6 passing |

In MOCK mode the evals prove that the engine and guardrails behave. **They do not measure model
quality**; that needs runs in LIVE mode.

## Quick start

Needs Python 3.11+, Node 20+ and GNU make.

**MOCK mode (no key):**

```
git clone https://github.com/AymanLakhnati/sensia-mission-control
cd sensia-mission-control
make dev
```

Open http://localhost:3000/demo. If port 8000 is busy: `make dev API_PORT=8010`.

**LIVE mode:** copy `.env.example` to `.env`, set `ANTHROPIC_API_KEY`, run `make dev`.
LIVE mode is tested against a fake SDK only; it has not yet been verified against the real API.

Other commands: `make check` (everything CI runs), `make evals`.

## Production roadmap

1. Postgres, with migrations.
2. Authentication, approver roles, and four-eyes approval for high-risk actions.
3. Real HubSpot, GA4, Meta Ads and Slack integrations behind the same gate.
4. n8n webhook triggers for inbound leads and scheduled reports.
5. Job queue with retries instead of in-process background tasks.
6. Langfuse tracing and live-model evals.
7. Per-run and per-client cost budgets.

---

Built with Claude Code; every part reviewed and tested by me.
