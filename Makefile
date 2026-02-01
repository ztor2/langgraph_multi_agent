.PHONY: help install install-dev sync lock format lint check test local-dev local-prod server clean docker-build docker-run

# Default target
help:
	@echo "Available commands:"
	@echo "  install      - Install production dependencies"
	@echo "  install-dev  - Install all dependencies including dev"
	@echo "  sync         - Sync environment with lock file"
	@echo "  lock         - Update lock file"
	@echo "  format       - Format code with black and isort"
	@echo "  lint         - Run pre-commit hooks"
	@echo "  check        - Run format and lint checks"
	@echo "  test         - Run tests"
	@echo "  local-dev    - Start local development server (DEV config)"
	@echo "  local-prod   - Start local server with production config"
	@echo "  server       - Start production server"
	@echo "  clean        - Clean cache and temporary files"
	@echo "  docker-build - Build Docker image"
	@echo "  docker-run   - Run Docker container"

# Dependency management
install:
	uv sync --no-dev

install-dev:
	uv sync

sync:
	uv sync

lock:
	uv lock

# Code quality
format:
	uv run black --line-length 120 .
	uv run isort --profile black --line-length 120 .

lint:
	uv run pre-commit run --all-files

check: format lint

# Testing
test:
	uv run python api/tests/test_chat_providers.py

# Development servers
local-dev:
	ENVIRONMENT=DEV uv run python api/main.py

local-prod:
	ENVIRONMENT=PROD uv run python api/main.py

server:
	uv run uvicorn api.main:create_app --host 0.0.0.0 --port 80 --timeout-keep-alive 65

# Utility
clean:
	find . -type f -name "*.pyc" -delete
	find . -type d -name "__pycache__" -delete
	find . -type d -name "*.egg-info" -exec rm -rf {} +
	rm -rf .pytest_cache
	rm -rf .coverage
	uv cache clean

# Docker commands
docker-build:
	docker build -t gen-ai .

docker-run:
	docker run -p 80:80 gen-ai

# Pre-commit setup
setup-hooks:
	uv run pre-commit install