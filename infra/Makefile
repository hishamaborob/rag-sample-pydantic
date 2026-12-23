.PHONY: up down logs ps reset bootstrap-dynamodb seed-prompts eval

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

# Creates the prompts in Langfuse. Never overwrites ones that already exist.
seed-prompts:
	cd .. && \
	LANGFUSE_HOST=http://localhost:3000 \
	LANGFUSE_PUBLIC_KEY=$$(grep '^LANGFUSE_INIT_PROJECT_PUBLIC_KEY=' infra/langfuse.env | cut -d= -f2) \
	LANGFUSE_SECRET_KEY=$$(grep '^LANGFUSE_INIT_PROJECT_SECRET_KEY=' infra/langfuse.env | cut -d= -f2) \
	uv run --group infra python infra/seed_langfuse_prompts.py

# Runs `uv run eval`, auto-injecting the LANGFUSE_* vars from langfuse.env
# so scores actually land in the self-hosted instance without you having to
# export anything yourself. Extra CLI flags pass through, e.g.:
#   make eval ARGS="--limit 5"
#   make eval ARGS="--with-generation"
eval:
	cd .. && \
	LANGFUSE_HOST=http://localhost:3000 \
	LANGFUSE_PUBLIC_KEY=$$(grep '^LANGFUSE_INIT_PROJECT_PUBLIC_KEY=' infra/langfuse.env | cut -d= -f2) \
	LANGFUSE_SECRET_KEY=$$(grep '^LANGFUSE_INIT_PROJECT_SECRET_KEY=' infra/langfuse.env | cut -d= -f2) \
	uv run eval $(ARGS)
