# Paths stay relative and quoted so this works in cmd, PowerShell and POSIX shells.
ifeq ($(OS),Windows_NT)
PYTHON ?= py -3.13
VENV_PY := ".venv/Scripts/python.exe"
else
PYTHON ?= python3
VENV_PY := .venv/bin/python
endif

.PHONY: setup dev dev-backend dev-frontend test

setup:
	cd backend && $(PYTHON) -m venv .venv
	cd backend && $(VENV_PY) -m pip install -r requirements.txt
	npm --prefix frontend install

# -j2 runs both servers in parallel
dev:
	$(MAKE) -j2 dev-backend dev-frontend

dev-backend:
	cd backend && $(VENV_PY) -m uvicorn app.main:app --reload --port 8000

dev-frontend:
	npm --prefix frontend run dev -- --port 3000

test:
	cd backend && $(VENV_PY) -m pytest -q
