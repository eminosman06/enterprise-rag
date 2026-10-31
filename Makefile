.PHONY: install install-dev run test lint security eval check docker

install:
	pip install -r requirements.txt

install-dev:
	pip install -e ".[dev]"

run:
	uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000

test:
	python -m pytest

lint:
	ruff check .

security:
	bandit -q -r app
	pip-audit -r requirements.txt || true

eval:
	python -m app.evaluation

check: lint security test eval

docker:
	docker compose up --build
