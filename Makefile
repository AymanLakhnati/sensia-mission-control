# Paths stay relative and quoted so this works in cmd, PowerShell and POSIX shells.
ifeq ($(OS),Windows_NT)
PYTHON ?= py -3.13
VENV_PY := ".venv/Scripts/python.exe"
else
PYTHON ?= python3
VENV_PY := .venv/bin/python
endif

# If port 8000 is taken: make dev API_PORT=8010
API_PORT ?= 8000
export NEXT_PUBLIC_API_URL = http://localhost:$(API_PORT)

.PHONY: setup dev dev-backend dev-frontend test check evals

setup:
	cd backend && $(PYTHON) -m venv .venv
	cd backend && $(VENV_PY) -m pip install -r requirements.txt
	npm --prefix frontend install

# -j2 runs both servers in parallel
dev:
	$(MAKE) -j2 dev-backend dev-frontend

dev-backend:
	cd backend && $(VENV_PY) -m uvicorn app.main:app --reload --port $(API_PORT)

dev-frontend:
	npm --prefix frontend run dev -- --port 3000

test:
	cd backend && $(VENV_PY) -m pytest -q

# Everything CI runs
check: test
	npm --prefix frontend run typecheck
	npm --prefix frontend run lint
	npm --prefix frontend test

evals:
	cd backend && $(VENV_PY) evals/run_evals.py
