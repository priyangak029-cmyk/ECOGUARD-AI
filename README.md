# ECOGUARD AI
**Environmental Intelligence for Healthier Communities**

A full-stack environmental-awareness prototype that brings air-quality, heat and basic water indicators into one community-facing dashboard.

## What it does
- Eleven responsive pages: Home, Dashboard, Air, Heat, Water, Combined Risk, Map, Community Reports and About.
- Flask JSON API with input validation and SQLite persistence.
- Environmental reading creation and history; admin-key-protected update/delete operations.
- Community report submission; admin-key-protected status changes and deletion.
- Dashboard metrics and Chart.js historical trends.
- Leaflet map with illustrative demo monitoring locations; the separate India page queries CPCB station data across participating Indian locations.
- Explainable combined screening score with explicit handling of missing indicators.
- Environmental intelligence endpoint (`/api/insights`) showing per-location data coverage, missing indicators, source-label caveats and reading freshness.
- India-wide CPCB station pollutant feed via the official data.gov.in API, with optional state and city filters and server-side API-key handling.
- IMD district-warning integration for India-wide weather and heat warnings, with district filtering, caching and explicit errors when IMD access is unavailable.
- Interactive CPCB/NWDP water explorer with server-side CSV retrieval, station/location filtering and physical, chemical and biological parameter groups (Tamil Nadu 2021–2025 pilot).
- Security headers, secure cookie defaults, production secret validation and automated tests.
- Render Blueprint and GitHub Actions test workflow.

## Important: honest data and AI claims
The seeded Chennai readings are **illustrative demo data**, not live sensor measurements. User-entered values are not independently verified. The combined score is a **transparent weighted screening heuristic**, not machine learning, a validated environmental-health model, a medical diagnosis or an official alert. It returns “Insufficient data” when no indicators are available. pH and turbidity alone cannot establish drinking-water safety; accredited laboratory testing and competent authorities are required.

This version does not claim that a predictive AI model exists. A defensible ML feature requires a suitable, documented, representative dataset, a held-out evaluation and clear performance reporting. Do not train or present a model on the seeded demo values as if they were real-world evidence.

## Run locally
Python 3.10+ recommended.
```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
# Copy .env.example to .env; set SECRET_KEY and ADMIN_API_KEY
python app.py
```
Open http://127.0.0.1:5000. The database is created automatically at `instance/ecoguard.db`.

## Configuration
- IMD district-warning access: the endpoint attempts the documented IMD service and reports a clear error if the host cannot access it; IMD portal registration or network allow-listing may be required.
- `DATA_GOV_IN_API_KEY`: optional key for the India-wide CPCB real-time air-quality dataset on data.gov.in. Register for an API key through the official Open Government Data platform and set it as a server environment variable; never put it in frontend JavaScript or commit it. Without the key, the India page explains that the feed is not configured.
- `SECRET_KEY`: required when `APP_ENV=production`; never commit it.
- `ADMIN_API_KEY`: required for reading updates/deletes and report status updates/deletes. Send it in the `X-Admin-Key` request header. Keep it private.
- `DATABASE_PATH`: optional database path; Render Blueprint uses its persistent disk.
- `APP_ENV=production`: enables secure session-cookie behavior and requires `SECRET_KEY`.

Public reading creation and community report submission remain open for the prototype. For a real public deployment, add user identity, abuse controls/rate limiting, moderation, and per-user authorization before inviting unrestricted public use.

## API
| Method | Endpoint | Purpose |
|---|---|---|
| GET | /api/health | Health check |
| GET | /api/locations | List locations |
| GET, POST | /api/readings | List/create readings |
| GET, PUT, DELETE | /api/readings/{id} | Read/update/delete reading (admin key for writes) |
| GET | /api/dashboard | Metrics and trend history |
| GET | /api/insights | Per-location data provenance, completeness and freshness summary |
| GET | /api/india/air-quality | India-wide CPCB station pollutant records; optional `state` and `city` filters; requires `DATA_GOV_IN_API_KEY` |
| GET | /api/india/heat-warnings | IMD district-wise warnings; optional `district` filter; IMD network access may require allow-listing |
| GET | /api/analysis/{air,heat,water,risk} | Indicator analysis |

| GET | /api/india/water-quality | CPCB/NWDP manual water records; `type=physical|chemical|biological`, optional `station` filter; Tamil Nadu 2021–2025 pilot | 
| GET, POST | /api/reports | List/create reports |
| PATCH, DELETE | /api/reports/{id} | Update/delete report (admin key required) |

Example reading submission:
```bash
curl -X POST http://127.0.0.1:5000/api/readings \
  -H "Content-Type: application/json" \
  -d '{"location_id":1,"source":"demo","aqi":72,"temp":32.5,"humidity":60}'
```
Use `source: measured` only when the value genuinely comes from an instrument or trusted measurement source. The API does not verify the origin.

Example admin request:
```bash
curl -X DELETE http://127.0.0.1:5000/api/readings/1 \
  -H "X-Admin-Key: YOUR_ADMIN_API_KEY"
```

## Tests
```bash
python -m unittest discover -s tests -v
```
The tests cover page/API availability, reading/report validation, admin authorization, security headers, environmental insights, mocked CPCB air/IMD warning responses, and mocked NWDP water CSV filtering. Browser interactions and external CDN/map availability still need a manual smoke test.

## Deploy on Render
Connect the repository to Render and create a Blueprint from `render.yaml`. Confirm the service has a persistent disk and configure `APP_ENV=production`, a strong unique `SECRET_KEY`, and a strong private `ADMIN_API_KEY` in the Render environment settings. The blueprint starts Gunicorn; Flask's development server is only for local use. For multi-instance production workloads, migrate to managed PostgreSQL and add authentication, rate limiting, monitoring and moderation.

## Repository structure
- `app.py` — Flask routes, SQLite schema, validation and explainable screening heuristic
- `templates/page.html` — page templates
- `static/css/style.css` — responsive forest/sage design
- `static/js/app.js` — API integration, charts, reports and map
- `tests/test_app.py` — API/security tests
- `render.yaml` — Render deployment blueprint

## 60-second hackathon pitch
ECOGUARD AI is a community-focused environmental information platform. It organizes air, heat and basic water indicators in one accessible dashboard, shows trends on a map, and lets residents submit local observations. Its combined screening score is explainable and transparent about missing data. The prototype deliberately distinguishes illustrative records from measured data and avoids presenting a simple formula as machine learning. The current intelligence layer also reports how complete and recent each location’s stored data is, while clearly distinguishing demo, community-submitted and user-labelled measured records. These source labels are not independently verified. The current data-source integrations include CPCB air records, IMD district warnings when service access is available, and server-side CPCB/NWDP water CSV retrieval for a Tamil Nadu 2021–2025 pilot. Broader state coverage requires mapping and validating each state's official resource. Evaluation of an ML model on a suitable real dataset remains future work.
