# Sarathi (सारथि)

> **The charioteer for your digital life.**  
> Sarathi drives your inbox, calendar, web research, routes, and GitHub tracking in the background, and always hands you the reins before it takes any real action.

See [SARATHI.md](./SARATHI.md) for the full architecture, design system, and product specification.

## Quick Start (Local Development)

### 1. Environment Variables
Copy `.env.example` to `.env` in `apps/api/` (or root) and fill in any API keys you have (Groq, Gemini, Tavily, etc.).

### 2. Backend (`apps/api`)
```bash
cd apps/api
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
uvicorn main:app --reload --port 8000
```

### 3. Frontend (`apps/web`)
```bash
cd apps/web
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). All `/api/v1/*` requests are proxied by Next.js rewrites to `BACKEND_URL` (default `http://127.0.0.1:8000`) so `httpOnly` auth cookies work on the same origin.
