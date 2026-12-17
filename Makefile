SHELL := /bin/bash

.PHONY: setup down lint test test-contracts test-e2e install-dialog test-dialog dev-backend dev-frontend

setup:
	docker compose -f ops/docker-compose.dev.yaml up -d

down:
	docker compose -f ops/docker-compose.dev.yaml down

lint:
	@test -f ops/docker-compose.dev.yaml
	@test -f .env.example
	@echo "lint scaffold checks passed"

test:
	@test -d apps
	@test -d services
	@test -d libs
	@test -d tests
	@echo "test scaffold checks passed"

test-contracts:
	@test -f libs/contracts/openapi/widget-api.yaml
	@test -f libs/contracts/ws/events.schema.json
	@test -f libs/contracts/error-codes.md
	@python3 -m json.tool libs/contracts/ws/events.schema.json >/dev/null
	@echo "contracts checks passed"

test-e2e:
	@PYTHONPATH=services/api-gateway:services/rtc-gateway:services/asr-service:services/dialog-manager:services/tts-service:services/retrieval-service/src:libs/common/providers/llm:libs/common/providers/embedding/src \
	python3 -m unittest -v tests/e2e/test_mvp_end_to_end.py

install-dialog:
	@python3 -m pip install -r services/dialog-manager/requirements.txt

test-dialog:
	@PYTHONPATH=services/dialog-manager:libs/common/providers/llm \
	python3 -m unittest -v services/dialog-manager/tests/test_dialog_manager_langgraph.py

dev-backend:
	cd services/api-gateway && API_HOST=127.0.0.1 REL_DB_DRIVER=sqlite python3 run.py

dev-frontend:
	cd front && npm run dev -- --host 127.0.0.1
