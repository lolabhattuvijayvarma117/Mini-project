# JyotishGPT — AI Vedic Astrology & Kundli Platform

A production monorepo pairing a **React + TypeScript** frontend with a **FastAPI + SQLAlchemy** backend powered by `pyswisseph` (Lahiri ayanamsha, built-in Moshier ephemeris).

## Monorepo Structure

```
.
├── .github/workflows/ci.yml   # Ruff, ESLint, Pytest, RAG eval gates, Vite build, Playwright & Docker build
├── Dockerfile                 # Multi-stage non-root production build (SPA + API + places + RAG index)
├── docker-compose.yml         # Local app + PostgreSQL 16 stack
├── render.yaml                # Render Docker web service + managed Postgres
├── .env.example               # Template of all backend & frontend env variables
├── scripts/
│   ├── build_places.py        # Builds backend/data/places.sqlite from GeoNames (CC BY 4.0)
│   ├── validate_passages.py   # Validates data/passages/*.jsonl knowledge files
│   ├── build_index.py         # Builds normalised multilingual embedding index (CPU)
│   ├── eval_rag.py            # Evaluates topic accuracy, referral recall, faithfulness & p95 latency
│   └── check_colors.py        # Enforces zero hardcoded colors outside design_tokens.json
├── data/
│   ├── passages/              # Knowledge passages JSONL files (verified rules + owner-added sources)
│   └── eval/questions.jsonl   # Evaluation dataset (EN/HI topics, sensitive referrals, off-topic)
├── backend/
│   ├── requirements.txt       # Pinned Python dependencies (psycopg[binary], fastembed, etc.)
│   ├── app/                   # FastAPI app, astronomy, places, rules, hybrid RAG, verifier, PDF, migrations
│   ├── data/                  # rules.csv, rules_hi.csv, transit_rules.csv, products*.csv, ashtakoota.json, places_fixture.sqlite
│   └── tests/                 # Pytest suites (places, hardening, RAG, astronomy, rules, shop)
└── frontend/
    ├── package.json
    ├── scripts/scan-locales.mjs
    ├── e2e/app.spec.ts        # Playwright E2E suite (EN + HI forbidden-word + flow checks)
    └── src/                   # React pages, components, locales (en.json, hi.json)
```

## Features

- **Full GeoNames Places Database (`/api/places/*`):** Every populated place in India (28 states + 8 union territories) plus worldwide cities >= 15,000 population (`backend/data/places.sqlite`), state/UT filter, 250ms debounced ARIA combobox supporting English & Devanagari (`काकीनाडा`), popular city chips, and manual lat/lon/tz entry. Place data from GeoNames (`geonames.org`), licensed CC BY 4.0.
- **3-Step Onboarding & Local Profile (`/profile`):** Language (`EN` / `हिन्दी`), birth details (noon fallback when exact time is unknown), place picker with snapshot storage + one-time legacy city migration, and `"Delete my data"`.
- **Hybrid RAG Chatbot (`/chat`):** Safety gate (keyword + semantic sensitive-question classifier), multi-turn context (`<= 500` chars message, `<= 6` history turns), topic union (keyword + semantic exemplar classification), Stage-1 chart rule matcher + Stage-2 verified passage retrieval (0.6 semantic + 0.4 chart-fit + MMR diversity), citation/faithfulness verifier, daily AI call cap (`LLM_DAILY_CALL_CAP`), and rule/passage source pills.
- **Horoscope (`/horoscope`), Panchang (`/panchang`), Kundli & PDF (`/kundli`), Matching (`/matching`), Dasha (`/dasha`), Shop (`/shop`, `/order/:id`, `/admin`):** Bilingual UI & readings, 36-point Ashtakoota matching, Vimshottari dasha timeline, downloadable PDF, order requests & server-verified idempotent Razorpay checkout, background order emails, rate limiting, security headers, and token-protected `/admin`.

## Local Development

### 1. Places Database & RAG Index
```bash
python -m venv .venv && source .venv/bin/activate
python -m pip install -r backend/requirements.txt
python scripts/build_places.py --output backend/data/places.sqlite
python scripts/validate_passages.py
python scripts/build_index.py
```

### 2. Database Migrations
SQLAlchemy + versioned migrations (`backend/app/migrations.py`, tracked in `schema_migrations`) run automatically on startup and can also be invoked explicitly:
```bash
python backend/app/migrations.py
```
`postgres://` and `postgresql://` URLs are normalized to `postgresql+psycopg://`. When `ENVIRONMENT=production`, startup refuses missing `DATABASE_URL` or SQLite URLs.

### 3. Backend & Tests
```bash
python -m pytest backend/tests -v
uvicorn app.main:app --app-dir backend/app --reload --port 8000 --proxy-headers
```

### 4. Frontend & E2E
```bash
cd frontend
npm install
npm run scan-locales
npm test
npm run build
npx playwright install chromium
npm run test:e2e
```

## Deploy (Docker / Render)

1. Build & run with Docker Compose locally:
   ```bash
   docker compose up --build
   ```
2. Or deploy on Render using `render.yaml` (`jyotishgpt-web` Docker service + linked `jyotishgpt-db` PostgreSQL database). Set secret env vars (`ADMIN_TOKEN`, `ANTHROPIC_API_KEY`, `RAZORPAY_*`, `OWNER_EMAIL`, email provider credentials) in the host environment—never commit them.

## Environment Variables (see `.env.example`)

| Variable | Purpose | Default |
|---|---|---|
| `ENVIRONMENT` | `development` or `production` (enforces Postgres + HSTS in prod) | `development` |
| `DATABASE_URL` | SQLAlchemy DB URL (`postgres://` normalized to `postgresql+psycopg://`) | `sqlite:///./jyoti_orders.db` |
| `ADMIN_TOKEN` | Secret header (`X-Admin-Token`) for `/admin` & `/api/admin/orders` | *(unset)* |
| `ANTHROPIC_API_KEY` | Optional server-side AI phrasing key | *(unset)* |
| `CLAUDE_MODEL` | Model identifier when AI phrasing is active | `claude-sonnet-5-5` |
| `LLM_DAILY_CALL_CAP` | Global daily AI call limit resetting at UTC midnight | `500` |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | Optional Razorpay checkout + signature/capture verification | *(unset)* |
| `OWNER_EMAIL`, `RESEND_API_KEY` / `SMTP_*` | Background order confirmation emails | *(unset)* |
| `CORS_ORIGINS`, `TRUSTED_PROXIES`, `FORWARDED_ALLOW_IPS` | Origin & reverse-proxy IP trust settings | `localhost` / `""` / `127.0.0.1` |
| `RATE_LIMIT_CHAT`, `RATE_LIMIT_ORDERS`, `RATE_LIMIT_ADMIN`, `RATE_LIMIT_CHART` | Per-IP 60s rate limits | `20`, `5`, `10`, `30` |
| `ADMIN_MAX_BAD_TOKENS`, `ADMIN_LOCKOUT_SECONDS` | Brute-force lockout thresholds | `10`, `900` |
| `RETENTION_DAYS` | Order retention period documented on Privacy page | `365` |
| `VITE_SHOP_OWNER_NAME`, `VITE_SHOP_ADDRESS`, `VITE_CONTACT_EMAIL`, `VITE_GRIEVANCE_CONTACT`, `VITE_SHIPPING_POLICY`, `VITE_CANCELLATION_POLICY`, `VITE_REFUND_POLICY` | Optional legal/policy strings shown on Privacy/Terms when set | *(unset)* |

## Disclaimer

JyotishGPT is an AI astrologer. For reflection and education only, not medical, legal or financial advice.
