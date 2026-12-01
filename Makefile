# Paths stay relative and quoted so this works in cmd, PowerShell and POSIX shells.
ifeq ($(OS),Windows_NT)
PYTHON ?= py -3
VENV_PY := ".venv/Scripts/python.exe"
else
PYTHON ?= python3
VENV_PY := .venv/bin/python
endif

# If port 8000 is taken: make dev API_PORT=8010
API_PORT ?= 8000
export NEXT_PUBLIC_API_URL = http://localhost:$(API_PORT)

# Marker files: dependencies are reinstalled only when these lists change.
BACKEND_DEPS := backend/.venv/.installed
FRONTEND_DEPS := frontend/node_modules/.installed

.PHONY: setup dev dev-backend dev-frontend test check evals

setup: $(BACKEND_DEPS) $(FRONTEND_DEPS)

$(BACKEND_DEPS): backend/requirements.txt
	cd backend && $(PYTHON) -m venv .venv
	cd backend && $(VENV_PY) -m pip install -r requirements.txt
	echo ok > "$@"

$(FRONTEND_DEPS): frontend/package-lock.json
	npm --prefix frontend ci
	echo ok > "$@"

# Works on a fresh clone: installs what is missing, then runs both servers.
dev: setup
	$(MAKE) -j2 dev-backend dev-frontend

dev-backend: $(BACKEND_DEPS)
	cd backend && $(VENV_PY) -m uvicorn app.main:app --reload --port $(API_PORT)

dev-frontend: $(FRONTEND_DEPS)
	npm --prefix frontend run dev -- --port 3000

test: $(BACKEND_DEPS)
	cd backend && $(VENV_PY) -m pytest -q

# Everything CI runs
check: test $(FRONTEND_DEPS)
	npm --prefix frontend run typecheck
	npm --prefix frontend run lint
	npm --prefix frontend test

evals: $(BACKEND_DEPS)
	cd backend && $(VENV_PY) evals/run_evals.py
