.PHONY: up down logs ps reset bootstrap-dynamodb

up:
	docker compose -f docker-compose.yml up -d

down:
	docker compose -f docker-compose.yml down

logs:
	docker compose -f docker-compose.yml logs -f

ps:
	docker compose -f docker-compose.yml ps

# Drops all local container volumes (DynamoDB + Qdrant data). Destructive.
reset:
	docker compose -f docker-compose.yml down -v

bootstrap-dynamodb:
	cd .. && uv run --group infra python infra/dynamodb/bootstrap_tables.py
