.PHONY: help build up down dev dev-down test test-cov logs shell local config clean

help:
	@echo "Enterprise Knowledge Chatbot"
	@echo ""
	@echo "Available targets:"
	@echo "  make build      - Build production Docker image"
	@echo "  make up         - Start production stack"
	@echo "  make down       - Stop production stack"
	@echo "  make dev        - Start development stack with hot reload"
	@echo "  make dev-down   - Stop development stack"
	@echo "  make test       - Run tests in Docker"
	@echo "  make test-cov   - Run tests with coverage in Docker"
	@echo "  make logs       - Follow production application logs"
	@echo "  make shell      - Open shell in running production container"
	@echo "  make local      - Run locally without Docker"
	@echo "  make config     - Validate production compose config"
	@echo "  make clean      - Remove Docker containers, volumes, and images"

build:
	docker compose -f docker/docker-compose.yml build

up:
	docker compose -f docker/docker-compose.yml up -d

down:
	docker compose -f docker/docker-compose.yml down

dev:
	docker compose -f docker/docker-compose.dev.yml up --build

dev-down:
	docker compose -f docker/docker-compose.dev.yml down

test:
	docker compose -f docker/docker-compose.dev.yml run --rm app pytest tests/ -v

test-cov:
	docker compose -f docker/docker-compose.dev.yml run --rm app pytest tests/ --cov=app --cov-report=html

logs:
	docker compose -f docker/docker-compose.yml logs -f app

shell:
	docker compose -f docker/docker-compose.yml exec app /bin/bash

local:
	uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

config:
	docker compose --env-file .env.example -f docker/docker-compose.yml config

clean:
	docker compose -f docker/docker-compose.yml down -v --rmi all
	docker compose -f docker/docker-compose.dev.yml down -v --rmi all
	docker system prune -f
