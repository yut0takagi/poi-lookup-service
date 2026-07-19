.PHONY: install test run lint docker-build docker-run fmt

VENV := .venv/bin

install:
	uv venv --python 3.12
	uv pip install -e ".[dev]"

test:
	$(VENV)/python -m pytest

lint:
	$(VENV)/ruff check app tests

fmt:
	$(VENV)/ruff format app tests

run:
	$(VENV)/uvicorn app.main:app --reload --port 8000

# Run against the real Google Places API (needs POI_PLACES_API_KEY in env/.env).
run-google:
	POI_PROVIDER=google $(VENV)/uvicorn app.main:app --reload --port 8000

# One-shot live check, e.g.: make try-google ARGS="くもん 東京都"
try-google:
	$(VENV)/python scripts/try_google.py $(ARGS)

docker-build:
	docker build -f deploy/Dockerfile -t poi-lookup-service .

docker-run:
	docker run --rm -p 8080:8080 --env-file .env poi-lookup-service
