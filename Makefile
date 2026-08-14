.PHONY: setup dev migrate seed lint format typecheck test eval check

export UV_CACHE_DIR := $(CURDIR)/.uv-cache

setup:
	uv sync

dev:
	uv run --no-sync python -m cineops

migrate:
	uv run --no-sync python -m cineops.migrate

seed:
	uv run --no-sync python -m cineops.seed

lint:
	uv run --no-sync ruff check .

format:
	uv run --no-sync ruff format .

typecheck:
	uv run --no-sync mypy

test:
	uv run --no-sync pytest

eval:
	uv run --no-sync python -m cineops.evaluation

check: lint typecheck test eval
