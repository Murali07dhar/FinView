PY := backend/.venv/bin/python
.PHONY: setup db seed run dev-api dev-web test test-report formulas
setup:
	python3 -m venv backend/.venv
	backend/.venv/bin/pip install -r backend/requirements-dev.txt
	cd frontend && npm ci && npm run build
db:
	cd backend && .venv/bin/python -m app.cli init-db
seed:
	cd backend && .venv/bin/python -m app.cli seed-sample
run:
	cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
dev-api:
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000
dev-web:
	cd frontend && npm run dev
test:
	cd backend && .venv/bin/python -m pytest -q tests
	cd frontend && npm run typecheck
test-report:
	cd backend && WRITE_TEST_REPORT=1 .venv/bin/python -m pytest -q tests
formulas:
	$(PY) scripts/make_formula_doc.py
