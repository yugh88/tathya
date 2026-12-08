PY := backend/.venv/bin/python
export PYTHONPATH := backend

.PHONY: test fetch-public ingest eval outputs api web lint all

test:
	cd backend && .venv/bin/python -m pytest

lint:
	cd backend && .venv/bin/ruff check tathya tests

fetch-public:
	scripts/fetch_public.sh

ingest-llm:  ## hybrid: deterministic + Gemini second read on PUBLIC documents only
	$(PY) -m tathya.cli ingest --llm

ingest:
	$(PY) -m tathya.cli ingest

eval:
	$(PY) -m tathya.cli eval

outputs:
	$(PY) -m tathya.cli outputs

api:
	cd backend && .venv/bin/uvicorn tathya.api.app:app --reload --port 8000

all: ingest outputs eval
