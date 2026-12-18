# Shortcuts for macOS/Linux (and Windows via Git Bash or WSL). See README for plain commands.
export DO_NOT_TRACK=1
JOB ?= daily_refresh

.PHONY: setup dev run transform ml test lint dbt-docs mlflow dashboard demo up down verify datacheck experiment

setup:      ## create .venv and install everything
	python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && cd dbt && dbt parse

dev:        ## Dagster UI at http://localhost:3000
	dagster dev -m trendscope.definitions

run:        ## full pipeline from the terminal (ingest -> dbt -> ML)
	cd dbt && dbt parse --quiet
	dagster job execute -m trendscope.definitions -j $(JOB)

transform:  ## dbt only: build models + run data tests
	cd dbt && dbt build

ml:         ## re-score without calling any APIs
	dagster job execute -m trendscope.definitions -j score_only

test:
	pytest -q

lint:
	ruff check .

dbt-docs:   ## dbt lineage docs at http://localhost:8080
	cd dbt && dbt docs generate && dbt docs serve --port 8080

mlflow:     ## MLflow UI at http://localhost:5000
	mlflow ui --backend-store-uri sqlite:///data/mlflow.db --port 5000

dashboard:  ## Streamlit at http://localhost:8501
	streamlit run app/streamlit_app.py

demo:       ## synthetic data in /tmp/trendscope-demo, then score it
	TRENDSCOPE_ROOT=/tmp/trendscope-demo python scripts/seed_demo.py
	cd dbt && TRENDSCOPE_DATA=/tmp/trendscope-demo/data dbt parse --quiet
	TRENDSCOPE_ROOT=/tmp/trendscope-demo TRENDSCOPE_DATA=/tmp/trendscope-demo/data dagster job execute -m trendscope.definitions -j transform_and_score

up:         ## Docker: Dagster + Streamlit + Superset
	docker compose up --build -d

down:
	docker compose down

verify:     ## checks picked from the diff (scripts/harness/verify.py); TIER=all for everything
	python scripts/harness/verify.py $(if $(TIER),--tier $(TIER),)

datacheck:  ## read-only raw data + marts checks
	python -m trendscope.datacheck

experiment: ## SPEC=experiments/specs/<id>.yaml
	python -m trendscope.ml.experiment $(SPEC)
