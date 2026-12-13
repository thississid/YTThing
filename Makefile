.PHONY: demo start build check

build:
	npm --prefix web ci
	npm --prefix web run build

demo: build
	DEMO_MODE=true APP_ORIGIN=http://127.0.0.1:8000 uv run uvicorn server.main:app --host 127.0.0.1 --port 8000 --no-access-log

start: build
	uv run uvicorn server.main:app --host 127.0.0.1 --port 8000 --no-access-log

check:
	uv run ruff check server tests
	uv run pytest -q
	npm --prefix web run lint
	npm --prefix web run typecheck
	npm --prefix web run test
	npm --prefix web run build
