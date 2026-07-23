# Urja Meter Ops — API Wrapper

This is my submission for the Flock Energy take-home. I spent around 6–7 hours on it over the day.

The task was to build a clean API on top of the legacy Urja Meter Ops portal. The portal had no API — everything was just HTML pages you'd click through. So I had to figure out how it works under the hood and build something that exposes the data programmatically.

---

## What I built

A **FastAPI service** that:
- Logs into the Urja portal and keeps the session alive
- Exposes clean JSON endpoints for meters, consumption, transformers, and the network hierarchy
- Caches the meter data locally so we don't hammer the portal on every request
- Also has a basic web dashboard I threw together as a bonus (it was fun)

**API docs (Swagger UI)**: http://localhost:8000/docs  
**Web Dashboard**: http://localhost:8000/  
**OpenAPI spec**: http://localhost:8000/openapi.json  

---

## How to run

```bash
# Install dependencies
pip install -r requirements.txt

# Start the server
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

It will log into the portal on startup and cache the meter data. First boot takes about 3–4 seconds.

No config needed — the credentials are set as defaults in `app/config.py`. If you want to override:

```bash
set PORTAL_EMAIL=operator@urja.local
set PORTAL_PASSWORD=urja-ops-2026
```

---

## Endpoints

| Method | Path | What it does |
|--------|------|-------------|
| GET | `/api/v1/meters` | List all meters, with search and filters |
| GET | `/api/v1/meters/{id}` | Single meter — specs + hierarchy + location |
| GET | `/api/v1/meters/{id}/consumption` | Half-hourly energy readings |
| GET | `/api/v1/transformers` | Distribution transformers list |
| GET | `/api/v1/hierarchy` | Full network hierarchy tree |
| GET | `/api/v1/analytics/summary` | Counts by status, phase, make |
| GET | `/api/v1/export/bulk` | All meters in one response |

### Sample curl

```bash
# Get meter list
curl http://localhost:8000/api/v1/meters?page=1

# Search by serial number
curl "http://localhost:8000/api/v1/meters?q=SE339"

# Filter active three-phase meters
curl "http://localhost:8000/api/v1/meters?status=Installed&phase=three"

# Get a specific meter
curl http://localhost:8000/api/v1/meters/J100000
```

Sample response for `/api/v1/meters/J100000`:
```json
{
  "meter_id": "J100000",
  "serial_no": "SE33962",
  "make": "HPL",
  "phase_type": "single",
  "install_status": "Decommissioned",
  "install_type": "Whole Current",
  "build": "legacy",
  "dt_code": "DT-001",
  "hierarchy": {
    "zone":   { "code": "Z-01",   "name": "Jaipur Zone 1" },
    "circle": { "code": "C-01",   "name": "Circle 1" },
    "dt":     { "code": "DT-001", "name": "Malviya Nagar DT 1" }
  },
  "location": { "latitude": 26.938961, "longitude": 75.830957 }
}
```

---

## Project structure

```
flock-energy-api/
├── app/
│   ├── main.py        # FastAPI app and all the routes
│   ├── client.py      # All the portal interaction logic (login, fetch, HMAC signing)
│   ├── models.py      # Pydantic response models
│   ├── services.py    # Cache + data processing
│   └── config.py      # Settings
├── static/
│   ├── index.html     # Web dashboard
│   ├── styles.css
│   └── app.js
├── openapi.json       # Auto-generated from FastAPI
├── PROTOCOL.md        # How I figured out the portal works
├── REFLECTION.md      # Answers to the reflection questions
├── README.md
└── requirements.txt
```

---

## Assumptions I made

- The bulk export endpoint (`/portal/export?page=1`) returns everything regardless of the `page` param — I tested it and it gave back all 403 meters, so I'm using it as the main sync path.
- Energy readings are the most recent available from the portal. There's no date filter I could find.
- I treated the hierarchy data embedded in each meter's export record as the source of truth for building the hierarchy tree.
- I'm caching meter data for 5 minutes. That's a guess — if this were production I'd ask what the actual update frequency is.

---

## What I skipped and why

- **No auth on the API itself** — didn't seem needed for a local service, but would be first thing to add before exposing externally
- **No tests** — I ran out of time. I manually tested all endpoints but didn't write pytest. Would definitely add these.
- **Timestamps aren't ISO 8601** — the portal returns `DD/MM/YYYY HH:MM` and I'm passing that through as-is. Proper parsing with IST timezone would be cleaner.
- **Synchronous HTTP client** — I used `httpx.Client` (sync) inside FastAPI (async). For this scale it's fine but technically not ideal.

---

## What I'd do with more time

1. Add proper ISO timestamp parsing with timezone
2. Write unit tests, especially for the HMAC signing logic
3. Add a date range filter to the consumption endpoint (would need to check if the portal supports it)
4. Better error messages when the portal is down or slow
5. SQLite for persistent caching and proper search

---

## Docs

- See [PROTOCOL.md](PROTOCOL.md) for how I figured out the portal's internals
- See [REFLECTION.md](REFLECTION.md) for the answers to the reflection questions
- OpenAPI spec is in [openapi.json](openapi.json) and also served live at `/openapi.json`
