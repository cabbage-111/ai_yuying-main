# API Gateway (P2 MVP)

Minimal REST gateway implementation for the frozen MVP contracts.

## Features

- `GET /v1/widget/config`
- `POST /v1/calls`
- `POST /v1/calls/{call_id}/end` (idempotent)
- `POST /v1/calls/{call_id}/feedback`
- Error envelope aligned with `libs/contracts/error-codes.md`
- Relational storage driver switch:
  - `REL_DB_DRIVER=mysql` + `MYSQL_DSN=mysql://user:pass@host:3306/db`
  - `REL_DB_DRIVER=sqlite` + `SQLITE_PATH=./data/aics.sqlite3`

## Run

```bash
cd services/api-gateway
python3 run.py
```

## Test

```bash
cd services/api-gateway
PYTHONPATH=. python3 -m unittest discover -s tests
```
