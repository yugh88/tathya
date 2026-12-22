PY := backend/.venv/bin/python
export PYTHONPATH := backend

.PHONY: test fetch-public ingest eval outputs api web lint all aws-bundle aws-up aws-down import-pack internal-template finetune finetune-data eval-model export-models serve-local demo-model aws-check aws-cost aws-leftovers aws-budget infra-test m365 openapi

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

openapi:  ## the API's OpenAPI description -> docs/api/openapi.json (a test fails if it is out of date)
	$(PY) -c "import json; from tathya.api.app import app; print(json.dumps(app.openapi(), indent=1, sort_keys=True))" > docs/api/openapi.json

m365:  ## Microsoft 365 Copilot package: validate against Microsoft's schemas, then zip (fill the env vars first: m365/README.md)
	$(PY) m365/build.py package

# ---------------------------------------------------------------- local model (Apple Silicon, MLX; nothing leaves the machine)
FT := finetune/.venv/bin/python
LOCAL_PORT ?= 8081

finetune-data:  ## training/dev/held-out task files from gold + silver + SYNTHETIC (finetune/data, git-ignored)
	$(PY) -I finetune/build_dataset.py

finetune: finetune-data  ## QLoRA sweep (rank x LR), then the final run; best dev val-loss adapter -> models/
	$(FT) finetune/train.py all

eval-model:  ## rules vs base vs fine-tuned on the held-out tasks, injection and end-to-end -> eval/model_eval.json
	$(PY) finetune/eval_model.py

export-models:  ## fused MLX weights, merged GGUF Q4_K_M, MLX-vs-GGUF parity -> finetune/export_parity.json
	$(FT) finetune/export_models.py all

serve-local:  ## the fine-tuned model on 127.0.0.1:$(LOCAL_PORT) (OpenAI-style API) for TATHYA_LLM_PROVIDER=local
	$(FT) -m mlx_lm server --model models/tathya-qwen2.5-7b-au-mlx --host 127.0.0.1 --port $(LOCAL_PORT)

demo-model:  ## live demo with the model ON: model + API + web on this Mac (http://localhost:13000; Ctrl-C stops all)
	scripts/demo_model.sh

# ---------------------------------------------------------------- AWS ap-south-1 (infra/, Terraform)
# The hackathon team account (organisers' participant guide; DECISIONS 51): SSO only, Mumbai only, USD 100 team budget.
#   aws configure sso            (once; profile name e.g. team)   then   aws sso login --profile team
#   make aws-up AWS_PROFILE=team OWNER="<your name>" PROJECT=<team name, e.g. AU-SFB-TeamNN>
# OWNER and PROJECT become the Owner / Project tags on every resource.
# The owner's own account under the same rules (DECISIONS 55): add ACCOUNT_MODE=own OWN_ACCOUNT_ID=<12 digits>
# AWS_PROFILE=<IAM user profile> to every aws-* target, and run `make aws-budget` once first.
OWNER ?=
PROJECT ?=
AWS_BUILD := build/aws
TF_VARS = -var owner="$(OWNER)" -var project="$(PROJECT)"

aws-check:  ## SSO TeamDeveloper session on the team account, ap-south-1, no static keys
	scripts/aws_guard.sh preflight

aws-cost:  ## team spend vs the USD 100 budget (billing lags by hours; plan to finish well under USD 90)
	scripts/aws_guard.sh spend

aws-leftovers:  ## anything still billable (cleanup checklist); run after aws-down, and again the next day
	scripts/aws_guard.sh leftovers

aws-budget:  ## ACCOUNT_MODE=own only: create the USD 100 monthly budget the spend gate reads (no email without consent)
	scripts/aws_guard.sh budget

infra-test:  ## the account guards (region, instance types, tags, log retention), offline with mock providers
	terraform -chdir=infra init -input=false -backend=false >/dev/null
	terraform -chdir=infra test

aws-bundle:  ## source (git archive of HEAD + the public filings + retriever weights) and the Next.js standalone build
	mkdir -p $(AWS_BUILD)
	git archive --format=tar -o $(AWS_BUILD)/source.tar HEAD
	tar -rf $(AWS_BUILD)/source.tar inputs/public/*.pdf models/bge-small-tathya/model.onnx
	gzip -9 -f $(AWS_BUILD)/source.tar
	cd frontend && NEXT_PUBLIC_API_URL= NEXT_PUBLIC_DEMO_MODE=1 TATHYA_STANDALONE=1 npx next build
	cp -R frontend/.next/static frontend/.next/standalone/.next/
	[ ! -d frontend/public ] || cp -R frontend/public frontend/.next/standalone/
	COPYFILE_DISABLE=1 tar -czf $(AWS_BUILD)/web.tar.gz -C frontend/.next/standalone .
	@ls -lh $(AWS_BUILD)

aws-up: aws-check aws-bundle  ## create or update the deployment; prints the HTTPS URL. Refused at USD 80 spent
	@[ -n "$(OWNER)" ] && [ -n "$(PROJECT)" ] || { echo 'set OWNER="<your name>" PROJECT=<team name>'; exit 2; }
	scripts/aws_guard.sh spend
	terraform -chdir=infra init -input=false
	terraform -chdir=infra apply -input=false $(TF_VARS) -var commit="$$(git rev-parse --short=12 HEAD)"

aws-down: aws-check  ## destroy everything the deployment created (the bucket is emptied first), then list leftovers
	@[ -n "$(OWNER)" ] && [ -n "$(PROJECT)" ] || { echo 'set OWNER="<your name>" PROJECT=<team name>'; exit 2; }
	terraform -chdir=infra destroy -input=false $(TF_VARS)
	scripts/aws_guard.sh leftovers
