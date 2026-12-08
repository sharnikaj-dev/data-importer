# Data Importer — Phase 1

Self-serve B2B data onboarding: upload a messy CSV/XLSX, map its columns to a target
schema, validate every row, fix bad cells inline, and export clean JSON or CSV.

- **Backend:** Flask + SQLAlchemy + Pandas/OpenPyXL + Pydantic, MySQL (MariaDB) with SQLite fallback
- **Frontend:** React 19 + TypeScript + Vite, plain responsive CSS

This repository implements **Phase 1 only**, structured so Phase 2 (fuzzy/chunked imports,
saved mappings) and Phase 3 (embed SDK, webhooks, audit log) can be layered on.

---

## Quick start

### 1. Database (XAMPP / MariaDB)

Start MySQL in the XAMPP control panel. The backend creates the `data_importer`
database, tables, and the two seed schemas automatically on boot.

```powershell
# Optional manual schema bootstrap
Get-Content backend\sql\schema.sql | C:\xampp\mysql\bin\mysql.exe -u root
```

### 2. Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env      # then edit DATABASE_URL / password
.\.venv\Scripts\python.exe run.py
```

The API listens on `http://127.0.0.1:5000`. Verify with:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/health
```

### 3. Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open the printed URL (defaults to `http://127.0.0.1:5173`). Vite proxies `/api` to
the Flask server on port 5000, so no CORS setup is needed in development.

> If port 5173 is taken by another project, Vite picks the next free port. Set
> `VITE_API_BASE_URL` in `frontend/.env.local` only when the API is not behind the proxy.

### 4. Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
```

55 tests cover parsing, type coercion, validation rules, inline fixes, export, and the
HTTP API (run against an isolated SQLite database).

---

## Configuration

`backend/.env`

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `mysql+pymysql://root:@127.0.0.1:3306/data_importer?charset=utf8mb4` | SQLAlchemy connection string |
| `ALLOW_SQLITE_FALLBACK` | `true` | Fall back to local SQLite when MySQL is unreachable |
| `SQLITE_FALLBACK_PATH` | `backend/instance/data_importer.db` | Fallback database file |
| `MAX_UPLOAD_MB` | `10` | Upload size limit |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed browser origins |
| `HOST` / `PORT` | `127.0.0.1` / `5000` | Dev server binding |
| `FLASK_DEBUG` | `true` | Debug mode |

Set `ALLOW_SQLITE_FALLBACK=false` in production so a bad MySQL config fails loudly.

---

## Import flow

1. **Choose schema** — pick a seeded schema or create a custom one in the UI.
2. **Upload** — `.csv` or `.xlsx`, up to 10 MB. The first sheet/header row becomes source columns.
3. **Map** — assign each target field a source column (one source per target). Exact and
   contains-style header matches are pre-filled; every mapping remains editable.
4. **Validate** — every row is checked against the schema. Counts, per-field error totals,
   and unmapped required fields are returned.
5. **Fix** — click any mapped cell in the validation grid to correct it; that row is
   revalidated and job totals update immediately.
6. **Export** — download JSON or CSV, either valid rows only or all rows with
   `_row_number`, `_is_valid`, and `_errors` diagnostics.

### Seed schemas

| Schema | Fields |
| --- | --- |
| Customer Contacts | `full_name`*, `email`*, `phone`, `company`, `plan_tier`* (free/pro/enterprise) |
| Product Inventory | `sku`*, `name`*, `price`*, `stock_qty`*, `category`* |

`*` = required. Seed data lives in `backend/app/db.py` and `backend/sql/schema.sql`.

### Validation rules

- **string** — any text, trimmed
- **email** — RFC-style address check
- **number** — numeric, normalized to float
- **integer** — whole number only
- **date** — common date formats normalized to `YYYY-MM-DD`
- **boolean** — `true/false`, `yes/no`, `1/0`, `y/n` (case-insensitive)
- **allowed_values** — case-insensitive membership
- **regex** — `fullmatch` against the normalized value
- Required fields must be present and non-empty; optional blank fields are allowed.

---

## API

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Service + database status |
| `GET` | `/api/schemas` | List target schemas |
| `POST` | `/api/schemas` | Create a schema (`name`, `description`, `fields[]`) |
| `POST` | `/api/imports/upload` | Multipart `schema_id` + `file`; parses and stores rows |
| `POST` | `/api/imports/<job_id>/validate` | Body `{ "mapping": { target_field: source_column } }` |
| `PATCH` | `/api/imports/<job_id>/rows/<row_id>` | Body `{ target_field, value }` (or `source_column`) |
| `GET` | `/api/imports/<job_id>/export` | `?format=json\|csv&only_valid=true\|false` |

Errors use a consistent shape:

```json
{ "error": "Human readable message", "code": "machine_code", "details": {} }
```

### Examples

```powershell
# Upload
curl.exe -X POST http://127.0.0.1:5000/api/imports/upload `
  -F "schema_id=1" -F "file=@sample_data\customer_contacts_messy.csv"

# Validate
curl.exe -X POST http://127.0.0.1:5000/api/imports/1/validate `
  -H "Content-Type: application/json" `
  -d "{\"mapping\":{\"full_name\":\"Full Name\",\"email\":\"Email Address\",\"phone\":\"Phone Number\",\"company\":\"Company Name\",\"plan_tier\":\"Plan Tier\"}}"

# Export valid rows as CSV
curl.exe "http://127.0.0.1:5000/api/imports/1/export?format=csv&only_valid=true" -o clean.csv
```

---

## Sample data

`sample_data/` contains deliberately messy files for demos and manual testing:

- `customer_contacts_messy.csv` — 10 rows, 5 valid / 5 invalid (bad email, unknown plan
  tiers, blank full name, non-numeric phone)
- `product_inventory_messy.csv` — 11 rows, 4 valid / 7 invalid (duplicate SKUs, negative
  price/stock, unknown category)
- `customer_contacts_messy.xlsx` — XLSX mirror of the contacts sample

---

## Project layout

```
backend/
  app/
    __init__.py           Flask app factory, error handlers, CORS
    config.py             .env-backed configuration
    db.py                 engine/session, MySQL bootstrap, schema seeding
    models.py             target_schemas / import_jobs / import_rows
    api_schemas.py        Pydantic request/response contracts
    routes/imports.py     all API endpoints
    services/
      file_parser.py      CSV/XLSX parsing, header normalization
      validator.py        mapping, coercion, row-level rules
      job_service.py      persistence, counts, summaries, row fixes
      exporter.py         JSON/CSV export
  sql/schema.sql          DDL + idempotent seed
  tests/                  pytest suite
  run.py                  dev entrypoint
frontend/
  src/
    App.tsx               flow orchestration
    api.ts                typed API client
    types.ts              shared types
    components/           SchemaSelector, FileUploader, ColumnMapper,
                          ValidationGrid, ExportPanel, Stepper
    styles.css            responsive design system
sample_data/              messy sample imports
```

### Data model

- `target_schemas` — `id`, `name`, `description`, `fields_json`, timestamps
- `import_jobs` — schema link, filename, status, row counts, `mapping_json`, timestamps
- `import_rows` — job link, row number, `raw_data_json`, `mapped_data_json`,
  `is_valid`, `errors_json`

Each row stores both the raw source cells and the normalized mapped values, so exports
and inline fixes never lose the original input.

---

## Phase 2 / Phase 3 hooks

Phase 1 keeps the seams clean for later work:

- **Fuzzy auto-mapping + saved mapping templates** — `validator.py` and `import_jobs.mapping_json`
  already isolate mapping logic; add confidence scoring and a `mapping_templates` table.
- **Chunked / background imports** — parsing and validation are separate services; move them
  behind a queue and add a `status` transition (`pending → validated → exported`).
- **Embeddable SDK + webhooks** — REST contracts are versionable under `/api`; add API keys,
  signed webhook payloads, and an `audit_events` table without touching row storage.
- **Multi-tenant auth** — `target_schemas` and `import_jobs` can gain `tenant_id` columns;
  all access already flows through the blueprint/service layer.

---

## Notes

- Uploads are capped at 10 MB (Flask `MAX_CONTENT_LENGTH` plus UI validation).
- Export requires a prior validation pass; unvalidated jobs return `409`.
- The development server is for local use only. Use a WSGI server (gunicorn/waitress)
  and `ALLOW_SQLITE_FALLBACK=false` in production.
