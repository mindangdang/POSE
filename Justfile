set shell := ["bash", "-cu"]

frontend_dir := "project/frontend"
backend_dir := "project/backend"
gpu_server_dir := "project/gpu_server"

frontend_port := "3000"
backend_port := "8000"
gpu_server_port := "8001"

default:
  @just --list

setup:
  python3 -m venv .venv && .venv/bin/python -m pip install --upgrade pip && .venv/bin/pip install -r project/backend/requirements-dev.txt && cd {{frontend_dir}} && npm ci --ignore-scripts

dev:
  trap 'kill "$backend_pid" "$model_pid" "$frontend_pid" 2>/dev/null || true' EXIT INT TERM; .venv/bin/python -m uvicorn project.backend.main:app --reload --host 0.0.0.0 --port {{backend_port}} & backend_pid=$!; GPU_SERVER_PORT={{gpu_server_port}} .venv/bin/python -m uvicorn project.gpu_server.main:app --host 0.0.0.0 --port {{gpu_server_port}} & model_pid=$!; cd {{frontend_dir}} && npm run dev -- --host 0.0.0.0 & frontend_pid=$!; wait

frontend:
  cd {{frontend_dir}} && npm run dev -- --host 0.0.0.0

backend:
  BACKEND_PORT={{backend_port}} .venv/bin/python -m uvicorn project.backend.main:app --reload --host 0.0.0.0 --port {{backend_port}}

model-server:
  GPU_SERVER_PORT={{gpu_server_port}} .venv/bin/python -m uvicorn project.gpu_server.main:app --host 0.0.0.0 --port {{gpu_server_port}}

gpu_server:
  just model-server

migrate:
  .venv/bin/python -m alembic -c project/backend/alembic.ini upgrade head

lint:
  .venv/bin/python -m ruff check --select E4,E7,E9,F project/backend/search_engine project/backend/tests project/backend/app/search project/backend/app/runtime project/backend/app/api/router.py project/backend/app/db/models/search.py project/backend/app/db/models/product_search.py project/backend/app/repositories/product_index.py project/backend/app/manage/settings.py project/backend/migrations/versions/0003_embedding_space_metadata.py project/backend/migrations/versions/0004_session_preferences.py project/backend/migrations/versions/0005_product_retrieval.py project/gpu_server/generic_models.py project/gpu_server/generic_routes.py
  cd {{frontend_dir}} && npm run lint

typecheck:
  .venv/bin/python -m mypy --ignore-missing-imports --follow-imports=silent --explicit-package-bases project/backend/search_engine project/backend/app/search project/backend/app/runtime project/backend/app/repositories/product_index.py project/backend/app/db/models/product_search.py
  cd {{frontend_dir}} && npx tsc --noEmit

test:
  .venv/bin/python -m pytest project/backend/tests -q -m "not integration"
  cd {{frontend_dir}} && npm test

test-integration:
  .venv/bin/python -m pytest project/backend/tests -q -m integration

test-e2e:
  cd {{frontend_dir}} && npm run test:e2e

eval:
  .venv/bin/python -m project.backend.search_engine.evaluation.product_dataset
  .venv/bin/python -m project.backend.search_engine.evaluation.product_benchmark

eval-legacy:
  .venv/bin/python -m project.backend.search_engine.evaluation.benchmark

setup-autorag:
  uv venv --python 3.12 .venv-autorag
  uv pip install --python .venv-autorag/bin/python -r project/backend/search_engine/evaluation/requirements-autorag.txt

eval-autorag:
  .venv-autorag/bin/python -m project.backend.search_engine.evaluation.product_autorag

smoke:
  .venv/bin/python -m project.backend.search_engine.smoke

check:
  just lint
  just typecheck
  just test
  just test-integration
  just test-e2e

all:
  just dev
