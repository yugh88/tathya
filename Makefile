PY := backend/.venv/bin/python
export PYTHONPATH := backend

.PHONY: test fetch-public ingest eval outputs api web lint all aws-bundle aws-up aws-down import-pack internal-template

test:
	cd backend && .venv/bin/python -m pytest

lint:
	cd backend && .venv/bin/ruff check tathya tests

fetch-public:
	scripts/fetch_public.sh

ingest-llm:  ## hybrid: deterministic + the local model (gap fill) on PUBLIC documents only
	$(PY) -m tathya.cli ingest --llm

ingest:
	$(PY) -m tathya.cli ingest

eval:
	$(PY) -m tathya.cli eval

import-pack:  ## make import-pack PACK=<folder|zip> DEAL=<name> [AS_OF=YYYY-MM-DD]
	$(PY) -m tathya.cli import-pack "$(PACK)" "$(DEAL)" $(AS_OF)

internal-template:  ## rebuild the blank internal data template and the SYNTHETIC sample
	$(PY) -m tathya.internal.workbook

outputs:
	$(PY) -m tathya.cli outputs

api:
	cd backend && .venv/bin/uvicorn tathya.api.app:app --reload --port 8000

all: ingest outputs eval

# ---------------------------------------------------------------- AWS ap-south-1 (infra/, Terraform)
# One command up, one command down. OWNER is the Owner tag (a team or role name, not an email address).
OWNER ?= tathya-team
AWS_BUILD := build/aws

aws-bundle:  ## source (git archive of HEAD + the public filings + retriever weights) and the Next.js standalone build
	mkdir -p $(AWS_BUILD)
	git archive --format=tar -o $(AWS_BUILD)/source.tar HEAD
	tar -rf $(AWS_BUILD)/source.tar inputs/public/*.pdf models/bge-small-tathya/model.onnx
	gzip -9 -f $(AWS_BUILD)/source.tar
	cd frontend && NEXT_PUBLIC_API_URL= TATHYA_STANDALONE=1 npx next build
	cp -R frontend/.next/static frontend/.next/standalone/.next/
	[ ! -d frontend/public ] || cp -R frontend/public frontend/.next/standalone/
	tar -czf $(AWS_BUILD)/web.tar.gz -C frontend/.next/standalone .
	@ls -lh $(AWS_BUILD)

aws-up: aws-bundle  ## create or update the deployment; prints the HTTPS URL
	terraform -chdir=infra init -input=false
	terraform -chdir=infra apply -input=false -var owner="$(OWNER)" -var commit="$$(git rev-parse --short=12 HEAD)"

aws-down:  ## destroy everything the deployment created (the bucket is emptied first)
	terraform -chdir=infra destroy -input=false -var owner="$(OWNER)"
