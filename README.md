# CareLink Follow-Up

Small runnable demonstration of a clinic follow-up workflow. The API uses FastAPI with SQLite; the browser client is React and TypeScript. SQLite keeps setup local and simple, while SQL window functions calculate the latest visit and database-side filtering without loading the patient list into application memory.

## Run from a clean checkout

Requires Python 3.11+ and Node.js/npm. From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

The first API start applies the migration to `carelink.db`. In a second terminal, populate a small sample and start the UI:

```powershell
python seed.py --patients 10000 --visits 40000
cd web
npm install
npm run dev
```

Open the Vite address (normally http://localhost:5173); its development proxy forwards `/api` to `http://localhost:8000`. For production, serve the built files behind a same-origin reverse proxy. API tests: `python -m pytest tests/test_api.py -p no:cacheprovider`.

Demo tokens: `clinician-fac0101` (FAC-0101 clinician), `clinician-fac0207` (FAC-0207 clinician), `district-demo` (read-only district user). Never use these outside this invented local exercise. A national role and facility admin are architectural roles only; this slice implements the required clinician and district roles.

## Behavior and assumptions

GET requires a facility and defaults to all three statuses, seven overdue days, 50 rows per page, and descending days overdue. It accepts one or more `status` query values. POST records each contact attempt. The migration creates facilities, patient, visit and contact tables and indexes for patient visit recency and contact recency.

For same-day visits, the greatest inserted visit id wins deterministically. A next appointment on the visit date is listed due soon if the reference date is that date, or missed thereafter. Future-dated visits are excluded from latest-visit selection until their visit date arrives. Calendar days are interpreted directly as CAT dates; timestamps for contact events are normalized to UTC.

The seed generator accepts 100,000 patients and 400,000 visits by default, with smaller counts for local trials. Seeded names and data are wholly fabricated. Recommended production changes: PostgreSQL, authenticated identity provider with facility/district/national scopes, TLS, audit trail, secrets manager, encrypted backups, rate limits, and tested migrations.

## Accessibility and scale

The screen uses associated native labels and selects; loading/errors use live announcement roles and errors offer keyboard-operable retry; every status is text and not color alone. I chose not to add keyboard shortcuts because native controls already provide predictable operation.

For 10,000+ rows on older 4 GB computers, keep server filtering and bounded pages, add cursor pagination for deep traversal, virtualize visible rows only if profiling warrants it, avoid large client-side state and heavy charting, and verify on representative old hardware. The demo returns up to 200 rows per page; previous/next navigation is the next screen improvement.

## Simplifications and next steps

This is an online vertical slice: no offline write queue, sync protocol, full identity management, lab/reporting adapters, CI pipeline, or production deployment. Next I would harden request idempotency and audit, add cursor navigation and UI tests, then validate a facility sync prototype under interrupted connectivity. The architecture note explains the target approach.

## AI declaration and time

An AI assistant substantially helped draft and implement this assessment. Review the code, run the commands, and be ready to explain and modify every part before submission. Work completed within the planned assessment window is not independently time-tracked here; adjust this statement if that is not accurate for your own use.
