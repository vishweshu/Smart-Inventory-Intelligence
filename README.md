# ClarityStock AI

**Tagline:** *Understand Clearly. Predict Early. Act Confidently.*

ClarityStock AI is an ambiguity-aware agentic inventory intelligence and supply chain risk management platform built for manufacturing operations. It unifies two core capabilities into one cohesive system:

1. **Operational Intelligence** — Real-time net inventory availability (`On-hand + Confirmed Incoming − Allocated`), idempotent streaming event ingestion, deterministic material allocation, CRD delivery risk prediction, and human-approved procurement workflows.
2. **Language Intelligence** — Natural-language ambiguity detection across 7 ambiguity categories (`LEXICAL`, `REFERENTIAL`, `QUANTITATIVE`, `TEMPORAL`, `CONTEXTUAL`, `SCOPE`, `INTENT`) plus `NO_AMBIGUITY`, 0–100 uncertainty scoring, interactive contextual clarification, and grounded AI Copilot tool execution.

---

## Architecture

- **Frontend (`frontend/`)**: React 18, TypeScript, Vite, Tailwind CSS, Lucide Icons, Recharts, React Router, TanStack Query.
- **Backend (`backend/`)**: Python, FastAPI, Pydantic v2, SQLAlchemy ORM, Scikit-learn, optional spaCy NLP, PyJWT + PBKDF2-SHA256 authentication, Server-Sent Events & WebSockets.
- **Database**: Normalized 24-table schema supporting PostgreSQL in Docker/production and SQLite locally for zero-config development.
- **AI Provider Abstraction**: Configurable Gemini (`GEMINI_API_KEY`) or OpenAI (`OPENAI_API_KEY`) via server-side environment variables, with an explicit `local-deterministic` mode when no API key is configured.

---

## Quick Start (Local Development)

### 1. Backend (FastAPI)

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

On startup, the backend initializes the database schema and seeds realistic manufacturing demonstration data (`16` raw materials, `6` suppliers, `22` customer orders, historical deliveries, purchase orders, events, alerts, and recommendations).

### 2. Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

---

## Docker Compose Deployment (PostgreSQL + Backend + Frontend)

```bash
cp .env.example .env
docker compose up --build
```

- Frontend UI: `http://localhost:3000`
- Backend API & Docs: `http://localhost:8000/docs`

---

## Demo Accounts

| Role | Email | Password | Permissions |
| --- | --- | --- | --- |
| Inventory Planner | `planner@claritystock.ai` | `Planner123!` | Inventory, allocations, risk, AI Copilot, create PO proposals |
| Procurement Manager | `procurement@claritystock.ai` | `Procure123!` | Suppliers, approve/reject PO proposals, procurement reports |
| Operations Manager | `operations@claritystock.ai` | `Ops123!` | Operational overview, delivery risks, reports, event replay |
| System Administrator | `admin@claritystock.ai` | `Admin123!` | Full user management, settings, allocation policies, audit logs |

---

## Featured Demonstration Scenarios

1. **RM-102 Shortage Scenario**:
   - `RM-102` (Aerospace Aluminum Plate 6061) has `100` On-hand + `50` Confirmed Incoming − `120` Allocated = `30` Net Available (`25` unconfirmed draft PO units are intentionally excluded).
   - Customer order `ORD-1005` requires `60` units, creating a `30`-unit shortage before safety stock (`40`).
2. **Ambiguity Detection & Clarification**:
   - Enter `"Prioritize the urgent orders."` or `"Order enough RM-102."` in **AI Copilot** or **Ambiguity Resolution** to inspect structured clarification options and uncertainty quantification.
   - Enter `"How much RM-102 is available right now?"` to verify zero unnecessary clarification prompts.
3. **Idempotent Event Pipeline**:
   - Open **Event Monitor** and trigger **Test Duplicate Idempotency** or **Simulate RM-102 Receipt (+25)** to observe duplicate protection and real-time dashboard updates.

---

## Running Automated Tests

```bash
cd backend
python -m pytest -v
```

Tests verify:
- Net availability calculation & unconfirmed PO exclusion
- Deterministic allocation & zero double-allocation
- Duplicate event idempotency, malformed DLQ handling, and replay
- Delivery risk projected ship dates & CRD comparison
- All 7 ambiguity categories, `NO_AMBIGUITY`, clarification/correction, and labeled 20-case benchmark Precision/Recall/F1
- Backend RBAC enforcement on purchase order approval & explicit confirmation requirements
