# JyotishGPT — AI Vedic Astrology & Kundli Platform

A production monorepo pairing a **React + TypeScript** frontend (static deploy on Vercel) with a **FastAPI + SQLAlchemy** backend (Docker deploy on Render + managed PostgreSQL) powered by `pyswisseph` (Lahiri ayanamsha, built-in Moshier ephemeris) and a **provider-agnostic AI astrologer** (`backend/app/astro_agent.py` + `backend/app/llm.py`).

## Architecture & Monorepo Structure

```
.
├── .github/workflows/ci.yml    # Ruff, Pytest, ESLint, color/locale/commerce scans, Vitest, Vite, Playwright & Docker build
├── Dockerfile                  # Non-root production container (+ built SPA, GeoNames places DB, --proxy-headers)
├── docker-compose.yml          # Local app + PostgreSQL 16 stack
├── render.yaml                 # Render Docker web service + managed Postgres blueprint
├── vercel.json                 # Vercel static frontend build, legacy redirects, & /api/* rewrite to Render backend
├── .env.example                # All backend & frontend environment variables (empty values)
├── scripts/
│   ├── build_places.py         # Builds backend/data/places.sqlite from GeoNames (CC BY 4.0)
│   ├── validate_passages.py    # Validates optional verified classical passages in data/passages/*.jsonl
│   ├── eval_agent.py           # Manual live LLM evaluation harness over data/eval/agent_questions.jsonl
│   ├── check_colors.py         # Enforces zero hardcoded colors outside design_tokens.json
│   └── check_no_shop.py        # Ensures no e-commerce leftovers return in the repo
├── data/
│   ├── passages/               # Optional owner-curated verified classical passages (empty by default)
│   └── eval/agent_questions.jsonl  # 150+ evaluation prompts (EN/HI/mixed, sensitive, injection, off-topic)
├── backend/
│   ├── requirements.txt        # Pinned Python dependencies (psycopg[binary], openai, anthropic, redis, etc.)
│   ├── app/                    # FastAPI app, astronomy, places, llm.py, guards.py, astro_agent.py, PDF, migrations
│   ├── data/                   # transit_rules.csv, daily.csv, ashtakoota.json, places_fixture.sqlite
│   └── tests/                  # Pytest suite (chart, places, hardening, fake-client LLM/agent tests)
└── frontend/
    ├── package.json
    ├── scripts/scan-locales.mjs
    ├── e2e/app.spec.ts         # Playwright E2E suite (EN & HI, streaming chat, onboarding, redirects, overflow)
    └── src/                    # React pages, components, locales (en.json, hi.json)
```

## Key Features

- **Provider-Agnostic AI Astrologer (`/chat`, `/api/chat`, `/api/chat/stream`):**
  - Free-first failover across **Google Gemini** (OpenAI-compatible endpoint), **Groq**, **OpenRouter**, **Ollama**, and **Anthropic**, with 60s cooldowns on 429/quota/timeouts/5xx, persistent daily caps in PostgreSQL/Redis, and plain chart-summary fallback when all providers fail.
  - Supports **context mode** (`LLM_MODE=context`, single request per turn with compact computed JSON chart + 9-body transits + 12-month dasha transitions + doshas + today's panchang) and **tools mode** (`LLM_MODE=tools`, bounded 3-step tool-calling loop).
  - Pre/post guards (`guards.py`): keyword + sensitive-exemplar referral gate (`health`, `legal`, `investment`, `self-harm`), injection & off-topic guard (`keyword` first-line `OK`/`REFER` or `llm` classifier mode), chart/dasha/date fact checker with single-retry correction, provider/model name output sanitizer, Hindi script check, and `"Based on your chart"` expandable chips sourced strictly from computed data.
- **Full GeoNames Places Database (`/api/places/*`):** Every populated India location + worldwide cities ≥ 15,000 population (`places.sqlite`), state/UT filter, 250ms debounced ARIA combobox supporting English and Devanagari (`काकीनाडा`), popular city chips, and manual coordinates. Place data from GeoNames (`geonames.org`), licensed CC BY 4.0.
- **Horoscope (`/horoscope`), Panchang (`/panchang`), Kundli & PDF (`/kundli`), Matching (`/matching`), Dasha (`/dasha`), Profile (`/profile`):** Bilingual EN/HI interface, deterministic Swiss Ephemeris calculations (`transit_rules.csv` / `daily.csv` for Moon-transit horoscope), 36-point Ashtakoota matching, downloadable PDF report (`Plain-Language Overview`), rate limiting, security headers, and operator-only `/api/health/llm` protected by `ADMIN_TOKEN`.

## LLM Provider Setup (Free Tiers & Paid Upgrades)

No model names are hardcoded in the application. Set credentials and choose current models (supporting tool calling if using `LLM_MODE=tools`) from each provider's documentation:

1. **Google Gemini:** Set `GEMINI_API_KEY` and `GEMINI_MODEL` (uses `https://generativelanguage.googleapis.com/v1beta/openai/`).
2. **Groq:** Set `GROQ_API_KEY` and `GROQ_MODEL` (uses `https://api.groq.com/openai/v1`).
3. **OpenRouter:** Set `OPENROUTER_API_KEY` and `OPENROUTER_MODEL` (uses `https://openrouter.ai/api/v1`).
4. **Ollama (local/self-hosted):** Set `OLLAMA_BASE_URL` (e.g. `http://localhost:11434`) and `OLLAMA_MODEL`.
5. **Anthropic (paid upgrade):** Set `ANTHROPIC_API_KEY` and `CLAUDE_MODEL`.

Configure priority order via `LLM_PROVIDER_ORDER` (default `gemini,groq,openrouter,ollama,anthropic`), daily caps via `<PROVIDER>_DAILY_CAP`, `LLM_MODE=context|tools`, and `GUARD_MODE=keyword|llm`. Note that free-tier terms on external providers may allow providers to use submitted text to improve their services (disclosed on `/privacy`).

## Local Development

```bash
python -m venv .venv && source .venv/bin/activate
python -m pip install -r backend/requirements.txt
python scripts/build_places.py --output backend/data/places.sqlite
python -m pytest backend/tests -v
uvicorn app.main:app --app-dir backend/app --reload --port 8000 --proxy-headers
```

Frontend:

```bash
cd frontend
npm ci
npm run scan-locales
npm run lint
npm test
npm run build
npx playwright install chromium
npm run test:e2e
```

Live LLM evaluation (manual, requires configured provider keys in env):

```bash
python scripts/eval_agent.py --dataset data/eval/agent_questions.jsonl
```

## Deployment (Render Docker Backend + Vercel Static Frontend)

1. **Backend (Render):** Connect the repo using `render.yaml` (`jyotishgpt-web` Docker service + `jyotishgpt-db` PostgreSQL). During `docker build`, `scripts/build_places.py --min-places 100000` bakes the full GeoNames places SQLite database into the image so zero downloads happen at runtime. Configure secret env vars (`ADMIN_TOKEN`, LLM keys/models, `CORS_ORIGINS`) in Render.
2. **Frontend (Vercel):** Connect the same repo on Vercel. `vercel.json` builds the static Vite app (`frontend/dist`) and rewrites `/api/(.*)` to your Render backend URL. Set `VITE_OPERATOR_NAME`, `VITE_OPERATOR_ADDRESS`, `VITE_CONTACT_EMAIL`, and `VITE_GRIEVANCE_CONTACT` in Vercel if you want them shown on `/privacy` and `/terms`.
3. **Database & Backups:** `ENVIRONMENT=production` enforces a non-SQLite `DATABASE_URL` (`postgresql+psycopg://`) and runs versioned migrations automatically (`backend/app/migrations.py`). Enable scheduled Postgres snapshots on Render and periodically verify restore drills.
4. **Monitoring & Uptime:** Configure an external uptime monitor (e.g., UptimeRobot or Render health checks) against `GET /api/health` every 5 minutes. `ADMIN_TOKEN` protects `GET /api/health/llm`, which reports non-secret provider availability, cooldown remaining seconds, and remaining daily caps. Server logs record only provider ID, latency, status, and token counts—never request bodies, birth details, or user text.

## Disclaimer

JyotishGPT is an AI astrologer. For reflection and education only, not medical, legal or financial advice.
