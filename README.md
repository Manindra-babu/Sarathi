# Sarathi (सारथि)

> **The charioteer for your digital life.**  
> Sarathi is an AI-native, human-in-the-loop (HITL) multi-agent platform that coordinates inbox triage, calendar scheduling, live web verification, nearby route planning, GitHub skill matching, and background watchlist monitoring — while always pausing for your approval before taking any external action.

---

## Key Capabilities

- **Multi-Agent Orchestration (LangGraph):** A supervisor graph (`router → planner → specialized agents → verifier → action_proposer → approval_gate → executor → summarizer`) with parallel fan-out and real-time SSE node streaming (`RathGraph`).
- **Human-in-the-Loop (HITL) Safety Gate:** Uses LangGraph `interrupt_before=["executor"]` and persisted checkpoints (`SqliteSaver` / `PostgresSaver`). Side effects (sending emails, creating calendar events, submitting forms) pause until approved via the web dashboard or Telegram inline buttons.
- **Two-Way Telegram Charioteer:** Trigger runs directly from Telegram using plain text or `/run`, `/triage`, `/route`, `/status`, and `/pending`, and receive formatted HTML run summaries and one-tap approval cards.
- **Two-Tier Agent Memory (Redis + DB Fallback):** Short-term multi-turn conversation memory in Redis (`sarathi:mem:{user_id}:{channel}`, 24h TTL) and long-term user preferences (`UserMemory`), with automatic SQLite/Postgres fallback when Redis is unavailable.
- **Route & Nearby Places Intelligence:** Geocodes user locations (Settings profile or prompt overrides) via Nominatim, computes driving/walking ETAs with OSRM, supports custom search radii (`e.g. radius 30km`), and renders interactive Leaflet maps.
- **Source Trust & Verification Pipeline:** Cross-checks web claims with domain reputation scoring, lookalike-domain detection, URL deduplication, and user trust voting.
- **Background Watchlist & Scheduler:** APScheduler jobs monitor web pages, search queries, Gmail inbox rules, and GitHub releases on cron schedules with fingerprint diffing and Telegram/in-app alerts.

---

## Architecture

```mermaid
flowchart LR
    Web["Next.js 14 Web App"] -->|/api/v1/* proxy| API["FastAPI Backend"]
    TG["Telegram Bot"] -->|Polling / Webhook| API
    API --> Graph["LangGraph Supervisor"]
    Graph --> Agents["Gmail · Browser · Route · GitHub · Monitor"]
    Agents --> Gate{"HITL Approval Gate"}
    Gate -->|Approved| Exec["Executor & Summarizer"]
    API <--> Redis["Redis (Memory & SSE Pub/Sub)"]
    API <--> DB["SQLite / Postgres (State & Checkpoints)"]
```

---

## Tech Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | Next.js 14 (App Router), TypeScript, Tailwind CSS, React Flow, Leaflet, Three.js (`SarathiMascot`), TanStack Query |
| **Backend** | FastAPI, Python 3.12+, LangGraph, SQLAlchemy, APScheduler, Playwright, DuckDB, `python-telegram-bot` |
| **LLMs & Tools** | Groq, Gemini, Ollama (local fallback), Tavily Search, Nominatim, OSRM, Google Gmail & Calendar OAuth2 |
| **Storage & Memory** | Redis (`redis.asyncio`) with automatic SQLite / PostgreSQL (`AsyncPostgresSaver`) fallback |

---

## Repository Structure

```text
Sarathi/
├── apps/
│   ├── api/                 # FastAPI backend, LangGraph agents, integrations, tests
│   │   ├── core/            # Config, security (JWT/Fernet), LLM router, Redis/DB memory, SSE bus
│   │   ├── db/              # SQLAlchemy models, session & LangGraph checkpointer setup
│   │   ├── graph/           # Supervisor, router, planner, agents, verifier, HITL gate, summarizer
│   │   ├── integrations/    # Gmail, Calendar, GitHub, Telegram, Nominatim, OSRM, Tavily, PDF
│   │   ├── routers/         # REST & SSE API endpoints
│   │   ├── scheduler/       # APScheduler watchlist probes & cron jobs
│   │   ├── tests/           # Pytest suite
│   │   └── Dockerfile
│   └── web/                 # Next.js 14 frontend (App Router, RathGraph, RouteMap, Mascot)
├── .github/workflows/ci.yml # CI pipeline
├── docker-compose.yml       # Local multi-container stack
├── render.yaml              # Render Blueprint (API + Postgres + Redis)
└── .env.example             # Environment variable template
```

---

## Quick Start (Local Development)

### 1. Configure Environment Variables
Copy `.env.example` to `.env` at the repository root (or inside `apps/api/`) and fill in your API keys (`GROQ_API_KEY`, `GEMINI_API_KEY`, `TAVILY_API_KEY`, `TELEGRAM_BOT_TOKEN`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`).

### 2. Start the Backend (`apps/api`)
```bash
cd apps/api
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
uvicorn main:app --reload --port 8000
```

### 3. Start the Frontend (`apps/web`)
```bash
cd apps/web
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). Next.js rewrites `/api/v1/*` to `BACKEND_URL` (default `http://127.0.0.1:8000`) so `httpOnly` auth cookies remain same-origin.

### Running Tests
```bash
cd apps/api
python -m pytest -v -k "not live_devfolio"
```

---

## Deployment (Render + Vercel)

1. **Backend on Render:** Import this repository as a **Blueprint** using [`render.yaml`](./render.yaml). It provisions `sarathi-api` (Docker + Playwright), `sarathi-db` (PostgreSQL), and `sarathi-redis` (Key Value), and wires `DATABASE_URL` and `REDIS_URL` automatically.
2. **Frontend on Vercel:** Import this repository with **Root Directory** set to `apps/web` and set `BACKEND_URL` to your Render API URL.
3. **Production Webhooks & OAuth:**
   - Set `FRONTEND_ORIGIN` on Render to your Vercel URL.
   - Add `https://<your-vercel-domain>/api/v1/connect/google/callback` to Google Cloud OAuth Authorized Redirect URIs.
   - Point your Telegram bot webhook to `https://<your-render-api-url>/api/v1/telegram/webhook`.
