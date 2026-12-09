# CareLink Follow-Up

Runnable demonstration of a clinic follow-up workflow. The API requires PostgreSQL; the browser client is React and TypeScript. In the target deployment, the 400 reliably connected facilities call the national API directly, while the 800 intermittent and 300 often-offline sites use a local facility API backed by on-prem PostgreSQL.

## Run the app

Requires Docker Desktop or Docker Engine with the Compose plugin. This starts the React UI, FastAPI backend, and PostgreSQL 16. The API applies its migration when it starts; PostgreSQL data is kept in the `postgres_data` named volume.

Docker installs the app dependencies during the image build: Python packages from `requirements.txt` and frontend packages from `web/package-lock.json`. You do not need to create a `.venv` or install Python/Node packages on your computer to run the Compose version. The first `--build` may take longer while Docker downloads and installs them; later starts reuse the built images unless files change.

```powershell
docker compose up --build -d
```

Open http://localhost:8088 and sign in with one of the demo tokens below. Set `APP_PORT` in `.env` to change the local browser port. To load the appendix fixtures and a 10,000-patient / 40,000-visit sample into the empty database:

```powershell
docker compose --profile tools run --rm seed
```

The seed service defaults to 10,000 patients and 40,000 visits. Pass one-off counts directly when you run it, for example:

```powershell
docker compose --profile tools run --rm seed --patients 5000 --visits 20000
```

Use `--patients 100000 --visits 400000` for the assessment maximum. The seed script includes the Appendix fixtures within those totals. Seed data must be loaded into an empty patient/visit database. `docker compose down` stops the services but keeps the database volume; `docker compose down -v` deletes that volume and all its data.

If the database already has data, append the requested number of synthetic records without clearing it:

```powershell
docker compose --profile tools run --build --rm seed --append --patients 5000 --visits 20000
```

In append mode, the counts mean additional patients and visits. Visits are assigned to the newly added patients when any are created; if `--patients 0` is used, visits are distributed among patients already in the database. The Appendix fixtures are added only by a fresh, non-append seed.

The Compose password fallback (`carelink_dev_only`) is for local evaluation only. Set `POSTGRES_PASSWORD` in a local `.env` file for a different development password, and use a managed secret for any deployed environment. PostgreSQL is reachable to other containers on the Compose network and from the host only through the loopback binding on port 5432 (or the configured `DB_PORT`); it is not exposed to the LAN. The browser reaches the API through the web container's same-origin `/api` proxy. To access the database from a container, use `docker compose exec db psql -U carelink -d carelink`.

### Run the API and frontend locally

For local development, you can run PostgreSQL in Docker and the API and frontend directly on your computer. The database port is bound to `127.0.0.1` only. If port 5432 is already in use, set `DB_PORT` in `.env` (for example, `DB_PORT=5433`) and use that same port in `CARELINK_DATABASE_URL` below. If you changed `POSTGRES_PASSWORD`, replace the example password in the URL with your configured value.

In PowerShell, start PostgreSQL and create the Python virtual environment:

```powershell
docker compose up -d db
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
$env:CARELINK_DATABASE_URL = "postgresql://carelink:carelink_dev_only@localhost:5432/carelink"
$env:CARELINK_ALLOWED_ORIGINS = "http://localhost:5173"
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Keep that terminal open. In a second PowerShell terminal, install and start the React frontend:

```powershell
cd web
npm ci
npm run dev
```

Open the Vite address shown in the terminal, normally http://localhost:5173. The Vite development server forwards `/api` requests to the local API on port 8000. To create only the Appendix sample records in a fresh database, run `python seed.py --patients 6 --visits 7` from the project root after the API has started once. Activate `.venv` in the terminal where you run the API or seed script.

Run the PostgreSQL-backed API tests in their separate disposable database with `docker compose --profile test run --rm test`.

## Test API requests in Postman

Start the app with `docker compose up --build -d`. To test against the Appendix examples, load the sample data once into an empty development database with `docker compose --profile tools run --rm seed`.

### Check the signed-in identity

Create a `GET` request to `http://localhost:8088/api/auth/me`. In **Authorization**, select **Bearer Token** and enter `district-demo`. Send the request; expect `200 OK` with the district officer's demo role. Use `clinician-fac0101` to inspect the clinician identity instead.

### Fetch the overdue list

Create a `GET` request to `http://localhost:8088/api/follow-up`. Add these values under **Params**:

| Key | Value |
|---|---|
| `facility_id` | `FAC-0101` |
| `status` | `overdue` |
| `reference_date` | `2026-10-06` |
| `sort` | `days_overdue_desc` |
| `page` | `1` |
| `page_size` | `50` |

Set **Authorization → Bearer Token** to `district-demo`, then send. Expect `200 OK` with `page`, `page_size`, `total`, and `items`. The date and status reproduce the Appendix worked example.

### Record a contact attempt

Create a `POST` request to `http://localhost:8088/api/follow-up/p_8841/contacted`. Set **Authorization → Bearer Token** to `clinician-fac0101`. Under **Body**, select **raw** and **JSON**, then send:

```json
{
  "contacted_at": "2026-10-06T12:00:00Z",
  "note": "Contact attempt recorded for API testing"
}
```

Expect `204 No Content`. Repeat the POST with `district-demo`; it should return `403 Forbidden`, since district officers are read-only. Invalid query values, such as `status=unknown`, return `400` with the standard error object and a correlation ID.

## Deployment profiles

The browser always calls an API, never PostgreSQL directly. Set `VITE_API_BASE_URL` to the API origin at frontend build time (leave it empty for same-origin requests). Set `CARELINK_ALLOWED_ORIGINS` on the API if the UI is served from another origin.

- **400 stable-link facilities:** build the UI with `VITE_API_BASE_URL=https://national-api.example`; run the API against national PostgreSQL by setting `CARELINK_DATABASE_URL` to its connection URL.
- **800 intermittent and 300 offline facilities:** deploy the same API beside the on-prem PostgreSQL server and serve the UI locally, using an empty/same-origin `VITE_API_BASE_URL`. Set `CARELINK_DATABASE_URL` to that facility's PostgreSQL URL. The facility server continues local reads/writes through an internet outage.

Use a secret manager or protected service environment for database credentials; do not commit a connection URL. Configure TLS for PostgreSQL connections where traffic crosses a host boundary. The assessment slice supports database selection and client API routing, but its production-grade facility-to-national synchronization worker and protocol are not implemented; the outbox/replay behavior is an architecture target.

The UI starts with a demo sign-in page. Choose one of the listed demo identities; the app checks it against `GET /api/auth/me`, then displays the username, role and facility scope. Clinicians are restricted to their assigned facility and can open a patient-row form to submit a contact timestamp and optional note to the POST endpoint. District officers have read-only access and do not see the contact form. Demo tokens: `clinician-fac0101` (FAC-0101 clinician), `clinician-fac0207` (FAC-0207 clinician), `district-demo` (read-only district user). Never use these outside this invented local exercise. A national role and facility admin are architectural roles only; this slice implements the required clinician and district roles. Production authentication should use the Ministry identity provider with individual accounts, MFA and short-lived sessions.

## Behavior and assumptions

GET requires a facility and defaults to all three statuses, seven overdue days, 50 rows per page, and descending days overdue. It accepts one or more `status` query values. POST records each contact attempt. The migration creates facilities, patient, visit and contact tables and indexes for patient visit recency and contact recency.

For same-day visits, the greatest inserted visit id wins deterministically. A next appointment on the visit date is listed due soon if the reference date is that date, or missed thereafter. Future-dated visits are excluded from latest-visit selection until their visit date arrives; the PostgreSQL migration rejects future visit dates using CAT (UTC+02:00). Calendar days are interpreted directly as CAT dates; timestamps for contact events are normalized to UTC.

The seed generator includes the exact invented appendix patients, visits, and contact example on a fresh seed, then streams synthetic patient and visit rows into PostgreSQL with `COPY` for faster loading. It can generate 100,000 patients and 400,000 visits by default or append additional rows with `--append`. Production still needs an authenticated identity provider, audit trail, rate limits, encrypted backups, fleet monitoring, and tested migrations.

## Accessibility and scale

The screen uses associated native labels and selects; loading/errors use live announcement roles and errors offer keyboard-operable retry; every status is text and not color alone. I chose not to add keyboard shortcuts because native controls already provide predictable operation.

For 10,000+ rows on older 4 GB computers, keep server filtering and bounded pages, virtualize visible rows only if profiling warrants it, avoid large client-side state and heavy charting, and verify on representative old hardware. The UI requests 50 rows at a time and provides Previous/Next controls to navigate the server-paginated result. The API accepts page sizes up to 200; cursor pagination may be added for efficient deep traversal if profiling shows offset paging is too slow.

## Simplifications and next steps

This is an online vertical slice: it does not implement the facility-to-national sync protocol/worker, patient transfer workflow, full identity management, Kafka broker or lab producer/consumer, reporting adapters, CI pipeline, or production deployment. Kafka sits between the lab adapter and CareLink in the architecture; it is not included in the runnable Compose stack. The demo schema has a single facility assignment per patient and does not preserve transfer history. Next I would implement durable idempotent sync and versioned assignment history, then validate recovery at a facility pilot.

## AI declaration and time

An AI assistant substantially helped draft and implement this assessment. Review the code, run the commands, and be ready to explain and modify every part before submission. Work completed within the planned assessment window is not independently time-tracked here; adjust this statement if that is not accurate for your own use.
