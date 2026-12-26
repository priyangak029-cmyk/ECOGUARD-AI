# ECOGUARD AI
**Environmental Intelligence for Healthier Communities**

A responsive full-stack environmental-awareness prototype built with Flask, SQLite, HTML, CSS and JavaScript.

## Features
- Nine pages: Home, Dashboard, Air, Heat, Water, Combined Risk, Map, Community Reports and About.
- Flask REST API with validation and structured JSON responses.
- SQLite persistence for locations, environmental readings and community reports.
- Reading create/list/update/delete; community report create/list/status update/delete.
- Dashboard metrics and historical Chart.js trends.
- Leaflet map with OpenStreetMap tiles and illustrative Chennai monitoring locations.
- Transparent combined screening heuristic with plain-language explanation.
- Render deployment blueprint and automated API tests.

## Important data limitations
The seeded Chennai values are **illustrative demo data**, not live sensor measurements. Only label a record measured when it comes from a genuine instrument or trusted data source. The combined score is a transparent weighted heuristic, not machine learning, a validated environmental-health model, medical advice, an official alert or a diagnosis. pH and turbidity alone cannot establish drinking-water safety; use accredited laboratory testing and competent authorities.

## Run locally
Python 3.10+ recommended.
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
# Copy .env.example to .env and set a secure SECRET_KEY
python app.py
```
Open http://127.0.0.1:5000. The database is created automatically at `instance/ecoguard.db`.

## API
| Method | Endpoint | Purpose |
|---|---|---|
| GET | /api/health | Health check |
| GET | /api/locations | List locations |
| GET, POST | /api/readings | List/create readings |
| GET, PUT, DELETE | /api/readings/{id} | Read/update/delete reading |
| GET | /api/dashboard | Metrics and trend history |
| GET | /api/analysis/{air,heat,water,risk} | Indicator analysis |
| GET, POST | /api/reports | List/create reports |
| PATCH, DELETE | /api/reports/{id} | Update status/delete report |

Example:
```bash
curl -X POST http://127.0.0.1:5000/api/readings -H "Content-Type: application/json" -d '{"location_id":1,"source":"measured","aqi":72,"temp":32.5,"humidity":60}'
```
Use `source: measured` only for genuinely measured values.

## Tests
```bash
python -m unittest discover -s tests -v
```
Run the app locally and check the pages, chart CDN and map tiles in a browser before presenting. Automated API tests do not guarantee every browser interaction or third-party CDN availability.

## Deploy on Render
Connect this repository to Render and create a Blueprint from `render.yaml`. The blueprint installs requirements and starts Gunicorn. The configured persistent disk is required to retain SQLite data across restarts; check current Render plan and disk availability. For production multi-instance workloads, use managed PostgreSQL.

## Structure
- `app.py` — Flask routes, validation, SQLite schema and scoring heuristic
- `templates/page.html` — nine-page responsive interface
- `static/css/style.css` — forest/sage visual system and responsive styles
- `static/js/app.js` — API integration, charts, reports and map
- `tests/test_app.py` — API and validation tests
- `render.yaml` — Render deployment blueprint

## Hackathon pitch
ECOGUARD AI brings air quality, heat and basic water indicators into one community-focused platform. Residents can explore database-backed readings and trends, understand an explainable combined screening score, browse illustrative monitoring locations and submit observations with status tracking. The project focuses on explainability and responsible data communication rather than unsupported black-box AI claims.
