# Sensia Mission Control

Multi-agent growth operations platform with a human approval gate and a full audit log.

> Demo project. All companies, people and numbers in the seed data are invented.

**Status:** backend complete; UI shell with Mission and Approvals.

Port 8000 busy? `make dev API_PORT=8010`

![Mission page](docs/screenshots/mission.png)

```
cd backend
.venv\Scripts\python -m app.run all
```

## Quick start
```
make setup
make dev     # http://localhost:3000 (API on :8000)
make test
```

No API key needed (MOCK mode). Set `ANTHROPIC_API_KEY` for LIVE mode.

See [CLAUDE.md](CLAUDE.md) for architecture and conventions.
