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

docker-build:
	docker build -f deploy/Dockerfile -t poi-lookup-service .

docker-run:
	docker run --rm -p 8080:8080 --env-file .env poi-lookup-service
