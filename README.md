# STOCKPILOT AI
### Autonomous Inventory Intelligence & Supply Chain Risk Prediction Platform

STOCKPILOT AI is an enterprise supply-chain command center built for discrete and industrial manufacturers who must fulfill customer orders by their **Customer Request Date (CRD)**. It continuously processes operational events, computes deterministic material net availability, allocates inventory by transparent priority rules, predicts CRD delivery risks with grounded explanations, and orchestrates 6 specialized AI agents under strict human-in-the-loop procurement governance.

> **Core Governance Guarantee:** AI agents operate with **READ and RECOMMEND** permissions only. AI can **never** create a purchase order or send an email to a supplier without explicit human approval verified on the backend.

---

## Key Capabilities

1. **Command Center Dashboard**: 10 real-time database-driven KPIs, Inventory Health, Order Risk Distribution, Consumption & Forecast Demand Trend, Procurement Overview, CRD Performance, Live System Status, and Operational Activity Feed.
2. **Inventory Intelligence Engine**: `NET AVAILABILITY = ON-HAND + CONFIRMED INCOMING - ALLOCATED` (excluding cancelled shipments), physical vs. future stock separation, negative-stock prevention, moving-average consumption forecasting, and stale-feed detection.
3. **Intelligent Order Control Tower**: Deterministic calculation of material readiness date, projected ship date, predicted delay, risk score (`GREEN` / `YELLOW` / `ORANGE` / `RED`), and grounded root-cause explanations (e.g., `ORD-1024`).
4. **Transparent Material Allocation Engine**: Priority allocation (`CRD -> Order Date -> Order ID`), locked allocation protection, and an interactive non-destructive **Visual Allocation Simulator**.
5. **Supplier Intelligence**: Vendor OTD, average delay, risk scoring, late shipment history, and an **Alternative Supplier Recommendation Engine**.
6. **AI Agent Center & STOCKPILOT COPILOT**: 6 specialized agents (`InventoryWatcher`, `OrderRiskAnalyst`, `ProcurementIntelligenceAgent`, `SupplierMonitor`, `OperationsCopilot`, `DataQualityGuardian`) + tool-grounded conversational Copilot supporting local **Ollama**, **OpenAI-compatible APIs**, and zero-API **Deterministic Grounded** demo mode.
7. **Human-Gated Purchase Recommendations**: Shortage calculation + safety stock + MOQ + deduplication + manual email draft preview + backend-enforced RBAC approval workflow (`PROCUREMENT_MANAGER` / `ADMINISTRATOR`).
8. **Live Event Streaming Engine**: Redis Streams (`EventBus` abstraction ready for Kafka swap), idempotency via `processed_events`, validation, Dead Letter Queue (`dead_letter_events`), event replay, and WebSocket push updates.
9. **What-If Simulation Lab**: Non-destructive scenario testing for supplier delays, demand spikes, inventory shrinkage, lead-time changes, and emergency stock.
10. **RBAC, Evaluation & Reporting**: 4 roles, immutable audit logs, CSV exports, printable reports, and labeled validation benchmarks.

---

## Quick Start (Local Demo Mode — Zero External APIs Required)

### 1. Backend (FastAPI)
```bash
cd stockpilot-ai/backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
On startup, the backend automatically creates all 30+ normalized tables and seeds the realistic Indian manufacturing dataset (22 raw materials, 6 finished products, 10 suppliers, 16 customer orders, 3 warehouses, 30 days of historical consumption, and active alerts/recommendations).

### 2. Frontend (React + Vite + TypeScript)
```bash
cd stockpilot-ai/frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### Demo Credentials (Password: `StockPilot@2026`)
| Username | Role | Capabilities |
|---|---|---|
| `admin` | `ADMINISTRATOR` | Full access, user/role management, DLQ replay, audit logs |
| `planner` | `INVENTORY_PLANNER` | Inventory transactions, allocations, order risk analysis |
| `procurement` | `PROCUREMENT_MANAGER` | Supplier analytics, PO approval/rejection, manual email dispatch |
| `operations` | `OPERATIONS_MANAGER` | Order control tower, CRD performance, executive briefings |

---

## Docker Compose Deployment (PostgreSQL + Redis + Backend + Frontend)
```bash
cd stockpilot-ai
cp .env.example .env
docker compose up --build
```
- Frontend: `http://localhost:5173`
- Backend API Docs (Swagger): `http://localhost:8000/docs`

---

## Automated Tests
```bash
cd stockpilot-ai/backend
python -m pytest app/tests/test_stockpilot.py -v
```
Covers net availability, consumption & negative guards, duplicate event idempotency, malformed event DLQ isolation & replay, allocation priority, partial allocation, CRD risk & projected ship date, purchase recommendations, supplier comparison, human approval enforcement, RBAC blocking, and stale-feed detection.
