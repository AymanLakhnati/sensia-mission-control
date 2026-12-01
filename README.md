# Sensia Mission Control

Multi-agent growth operations platform with a human approval gate and a full audit log.

> Demo project. All companies, people and numbers in the seed data are invented.

**Status:** backend foundation (tools, approval gate, audit log, seed data). No API server or UI yet.

## Quick start
```
make setup
make dev     # http://localhost:3000 (API on :8000)
make test
```

No API key needed (MOCK mode). Set `ANTHROPIC_API_KEY` for LIVE mode.

See [CLAUDE.md](CLAUDE.md) for architecture and conventions.
