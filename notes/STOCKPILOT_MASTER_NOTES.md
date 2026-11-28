# StockPilot AI — Complete Platform Master Guide & Presentation Dossier

> **Confidential & Proprietary** — Complete System Documentation, File-by-File Technical Blueprint, Algorithmic Specifications, and Live Presentation Playbook for **StockPilot AI**.

---

## 1. Executive Pitch & High-Level Architecture

### The Problem in Modern Manufacturing & Supply Chain

Every year, discrete manufacturing and supply chain enterprises lose billions of dollars due to **preventable inventory stockouts, sudden supplier delivery delays, and human ambiguity in procurement orders**.
Existing solutions fail because:

1. **Traditional ERPs (SAP, Oracle, NetSuite)** are passive data warehouses. They record transactions after the fact, failing to flag stockouts until production lines are already idle.
2. **Generic AI Chatbots (ChatGPT wrappers)** hallucinate material numbers, invent lead times, and lack deterministic constraints, making them too risky for regulated manufacturing.
3. **Human Ambiguity in Procurement**: Operations teams frequently submit vague requests (e.g., _"Reorder those parts right away"_ or _"What is the cost of this?"_). In conventional systems, these either fail silently or cause erroneous multi-thousand-dollar purchase orders to be placed.

### The StockPilot AI Solution

**StockPilot AI** is an autonomous, ambiguity-aware inventory intelligence platform. It fuses **explainable machine learning (Scikit-Learn Logistic Regression)**, **natural language syntax parsing (Spacy & AST token classification)**, and **strictly deterministic operations research algorithms (CRD-first multi-constraint allocation)** with a modern, responsive web application.

```
+--------------------------------------------------------------------------------------------------+
|                                    STOCKPILOT AI ARCHITECTURE                                    |
+--------------------------------------------------------------------------------------------------+
                                                 |
         [ FRONTEND CLIENT ]                     |                 [ FASTAPI BACKEND ]
  React 18 + TypeScript + Vite + Tailwind        |         Python 3.11 + SQLAlchemy + SQLite
                                                 |
  +---------------------------------------+      |      +------------------------------------------+
  | Presentation & Interaction Layer      |      |      | API Router Layer                         |
  |  - Responsive AppShell Layout         | HTTP |      |  - /api/auth (JWT Authentication)        |
  |  - 19 Domain Pages                    |----->|----->|  - /api/intelligence (Copilot, Ambiguity)|
  |  - Floating Copilot (Docked Modal)    | JSON |      |  - /api/operations (Inventory, Orders)   |
  |  - Actionable Recommendation Cards    |      |      |  - /api/procurement_events (Webhooks)    |
  +---------------------------------------+      |      +------------------------------------------+
                     |                           |                           |
                     v                           |                           v
  +---------------------------------------+      |      +------------------------------------------+
  | Client State & Utilities              |      |      | Core Intelligence & Business Services   |
  |  - AuthContext (JWT + Role State)     |      |      |  - ambiguity_service.py (NLP AST Parser) |
  |  - apiFetch Client (Bearer Intercept) |      |      |  - risk_service.py (Logistic Regression) |
  |  - 1-Click Role Switcher              |      |      |  - allocation_service.py (Deterministic) |
  +---------------------------------------+      |      |  - ai_agent_service.py (Tool-Calling)    |
                                                 |      +------------------------------------------+
                                                 |                           |
                                                 |                           v
                                                 |      +------------------------------------------+
                                                 |      | Relational Database (SQLAlchemy ORM)     |
                                                 |      |  - Materials, InventoryBalances, BOMs    |
                                                 |      |  - CustomerOrders, PurchaseOrders        |
                                                 |      |  - SupplierDeliveries, AuditLogs         |
                                                 |      +------------------------------------------+
```

---

## 2. Where is the AI? (The 8 Intelligence Pillars)

To answer judges, professors, and enterprise executives who ask _"Where is the AI in this project?"_, StockPilot AI has **8 distinct mathematical and machine intelligence systems**:

```
+-------------------------------------------------------------------------------------------------------+
|                                  THE 8 INTELLIGENCE PILLARS OF STOCKPILOT                             |
+-------------------------------------------------------------------------------------------------------+

  1. AMBIGUITY RESOLUTION ENGINE               2. LOGISTIC REGRESSION DELAY PREDICTOR
     - Token & POS syntactic analyzer             - Scikit-Learn binary classifier
     - Referential, Lexical, Scope categorizer    - Factors lead times, order sizes & delay history
     - Calculates Uncertainty Score (0-100)       - Generates delay probability & confidence

  3. STOCKOUT & RUN-OUT FORECASTER             4. DETERMINISTIC ALLOCATION ENGINE
     - Burn rate & net availability algebra       - Priority-weighted Customer Required Date (CRD)
     - Dynamic days-of-supply remaining (DoSR)    - Multi-constraint BOM fulfillment
     - Buffer variance threshold alarms           - Zero-drift mathematical reproducibility

  5. TOOL-CALLING DATABASE COPILOT             6. ACTIONABLE RECOMMENDATIONS ENGINE
     - Grounded schema-constrained tools          - Proactive anomaly detection
     - Live SQL state inspection                  - 4 Action triggers: Simulate, Create PO,
     - Zero hallucination via deterministic path    Resolve, and Dismiss

  7. WHAT-IF IMPACT SIMULATION ENGINE          8. ROLE-ADAPTIVE EXECUTIVE BRIEFING & AUDIT
     - Sandboxed state mutation preview           - Dynamic synthesis based on active user role
     - Evaluates downstream cascade on orders     - Immutable cryptographic audit trail of all
     - Shows before-and-after stock delta           decisions made
+-------------------------------------------------------------------------------------------------------+
```

### Detailed Breakdown of the 8 Pillars:

#### Pillar 1: Ambiguity Resolution Engine (`ambiguity_service.py`)

- **Technology**: Spacy NLP dependency parser, regex AST token analyzer, uncertainty scoring heuristics.
- **Function**: Inspects natural language commands for 7 types of ambiguity:
  1. **REFERENTIAL**: Pronouns or bare demonstratives without clear antecedents (`this`, `that`, `these`, `it`).
  2. **LEXICAL**: Subjective, non-quantifiable adjectives (`urgent`, `critical`, `important`, `fast`).
  3. **SCOPE**: Broad reorder instructions without warehouse, category, or supplier bounds (`reorder low stock`).
  4. **TEMPORAL**: Missing date intervals or horizons (`how many orders are delayed?`).
  5. **NUMERICAL**: Missing batch sizes or units of measure (`order a bunch`).
  6. **CONDITIONAL**: Unspecified branching rules.
  7. **CROSS-ENTITY**: Ambiguity spanning multiple conflicting master data records.
- **Output**: Returns `detected_ambiguity: bool`, `uncertainty_score: int (0-100)`, `category`, and generated `clarifying_questions` with 1-click selectable rewrite suggestions.

#### Pillar 2: Supplier Delay & Lead Time Predictor (`risk_service.py`)

- **Technology**: `scikit-learn` Logistic Regression Classifier (`LogisticRegression(max_iter=300)`).
- **Features Extracted**:
  $$X = \begin{bmatrix} \text{Standard Supplier Lead Time (days)}, & \min\left(5.0, \frac{\text{Order Quantity}}{100.0}\right), & \mathbb{I}(\text{Historical Delay} > 2 \text{ days}) \end{bmatrix}$$
- **Function**: Trains incrementally on historical `SupplierDelivery` records. When evaluating open customer orders, it calculates the risk that incoming material shipments will miss Customer Required Dates (CRD).

#### Pillar 3: Dynamic Stockout & Run-Out Forecaster (`inventory_service.py`)

- **Technology**: Multi-echelon inventory algebra.
- **Formulas**:
  $$\text{Net Availability} = \text{On-Hand} + \text{Confirmed Incoming POs} - \text{Hard-Allocated} - \text{Safety Buffer}$$
  $$\text{Daily Consumption Rate (DCR)} = \frac{\sum_{t=1}^{N} \text{Daily Demand}_t}{N}$$
  $$\text{Days of Supply Remaining (DoSR)} = \frac{\text{Net Available Stock}}{\text{DCR}}$$
  $$\text{Projected Run-Out Date} = \text{Today} + \text{DoSR}$$

#### Pillar 4: Deterministic Stock Allocation Engine (`allocation_service.py`)

- **Philosophy**: AI predicts risks, but allocation of high-value inventory must be **100% deterministic and auditable**.
- **Algorithm**:
  - Orders are ranked by a tuple: `(CRD Date, Customer Tier Priority, Order Creation Timestamp, Order ID)`.
  - Inventory balances are decremented in FIFO sequence across active orders.
  - Generates immutable `Allocation` records with explicit status flags: `FULL`, `PARTIAL`, or `UNALLOCATED`.

#### Pillar 5: Controlled Tool-Calling AI Agent (`ai_agent_service.py`)

- **Technology**: Tool-calling schema architecture + Gemini / OpenAI API integration + Local Deterministic Engine fallback.
- **Safety Boundary**: The LLM is never given direct SQL write access. It can only execute pre-defined, read-only Python functions:
  - `tool_get_inventory_status(status_filter)`
  - `tool_get_material_availability(material_code)`
  - `tool_get_customer_orders(risk_only)`
  - `tool_create_po_proposal(material_code, quantity, justification)`
  - `tool_check_supplier_performance(supplier_id)`
  - `tool_run_allocation_simulation()`

#### Pillar 6: Actionable Recommendations Engine (`recommendations.py`)

- **Function**: Continuously scans materials where `net_availability < reorder_point` or orders where `risk_level == HIGH RISK`.
- **Workflow**: Emits structured cards with 4 distinct action primitives:
  1. **Simulate**: Computes a zero-risk preview of inventory delta and downstream order satisfaction.
  2. **Create PO**: Autonomously drafts a Purchase Order Proposal matching supplier Minimum Order Quantities (MOQ).
  3. **Resolve (✅)**: Closes the recommendation and records the resolution rationale.
  4. **Dismiss (✕)**: Suppresses non-critical alerts with reason tracking.

#### Pillar 7: What-If Disruption Simulator (`allocation_service.py` & `operations.py`)

- **Function**: Allows planners to simulate supply shocks (e.g., supplier factory shutdown, 30-day transit delay, 20% demand surge).
- **Execution**: Clones current database state into a memory sandbox, executes the allocation algorithm, and displays which specific customer orders would be delayed and the total financial penalty.

#### Pillar 8: Role-Adaptive Executive Briefings (`briefing_service.py`)

- **Function**: When a user logs in, the system dynamically synthesizes a tailored executive briefing:
  - _Plant Manager_: Focuses on production bottlenecks, critical materials, and line stoppages.
  - _Inventory Planner_: Focuses on safety stock deficits, reorder points, and run-out velocity.
  - _Procurement Officer_: Focuses on open PO proposals, supplier delay penalties, and volume discounts.

---

## 3. Complete File-by-File Technical Blueprint

Every file in the repository has a single, well-defined responsibility:

### 3.1 Backend Architecture (`backend/app/`)

```
backend/app/
├── main.py                     # Entry point, FastAPI application instance, CORS, lifespan startup
├── seed.py                     # Master database seeder (mock suppliers, materials, orders, users)
├── api/
│   ├── auth.py                 # Login, JWT issue, user registration, role verification
│   ├── intelligence.py         # Endpoints for Copilot, Ambiguity detection, Briefings
│   ├── operations.py           # CRUD endpoints for Materials, Orders, POs, Allocations
│   └── procurement_events.py   # Realtime webhook/event ingestion endpoint
├── core/
│   ├── config.py               # Pydantic Settings (DB URLs, JWT secret, environment variables)
│   ├── database.py             # SQLAlchemy Engine, SessionLocal factory, get_db dependency
│   ├── logging.py              # Structured logging configuration
│   └── security.py             # Passlib bcrypt hashing, PyJWT token creation and decoding
├── models/
│   ├── __init__.py             # Exposes all ORM models for alembic / metadata
│   └── models.py               # 16 SQLAlchemy Table models (Materials, Orders, Allocations, etc.)
├── schemas/
│   └── schemas.py              # Pydantic v2 schemas for request validation and response serialization
└── services/
    ├── ai_agent_service.py     # Tool-calling agent, tool definitions, conversation memory
    ├── allocation_service.py   # Deterministic CRD allocation algorithm & simulation
    ├── ambiguity_service.py    # NLP AST ambiguity analyzer & uncertainty scoring
    ├── analytics_service.py    # Aggregate KPI calculations, inventory valuation, trend math
    ├── audit_service.py        # Immutable audit logging service for compliance
    ├── briefing_service.py     # Role-based daily briefing text generator
    ├── event_service.py        # External procurement event feed & webhook processor
    ├── inventory_service.py    # Net availability, stock movement tracking, reorder logic
    ├── llm_provider.py         # Multi-provider client (Gemini, OpenAI, local-deterministic)
    ├── realtime_service.py     # In-memory WebSocket / broadcast manager
    └── risk_service.py         # Scikit-learn Logistic Regression supplier delay model
```

#### Detailed Breakdown of Key Backend Files:

1. **`backend/app/main.py`**
   - **Responsibility**: Initializes the `FastAPI` instance. Configures CORS middleware for frontend origins (`http://127.0.0.1:5179`, `http://localhost:5173`).
   - **Startup Lifespan**: Automatically invokes `create_tables()` and seeds initial database records via `seed_database()` if the database is blank.
   - **Router Mounts**: Mounts `/api/auth`, `/api/intelligence`, `/api/operations`, and `/api/events`.

2. **`backend/app/models/models.py`**
   - Contains 16 SQLAlchemy ORM models:
     - `User`: Handles authentication, role (`ADMIN`, `PLANT_MANAGER`, `INVENTORY_PLANNER`, `PROCUREMENT_OFFICER`, `VIEWER`), hashed password.
     - `Material`: Raw materials/SKUs with category, unit cost, safety stock, lead time, and current status (`Healthy`, `Low Stock`, `Critical`).
     - `InventoryBalance`: Physical on-hand stock and reserved quantities partitioned by warehouse.
     - `CustomerOrder`: Sales orders with Customer Name, Tier (`STRATEGIC`, `ENTERPRISE`, `STANDARD`), Customer Required Date (CRD), and Priority Rank (1–3).
     - `MaterialRequirement`: Bill of Materials (BOM) linking Customer Orders to required Material quantities.
     - `Allocation`: Deterministic allocation mapping of available material to specific customer orders.
     - `Supplier`: Vendor directory with reliability score, on-time percentage, and average lead time.
     - `SupplierDelivery`: Historical shipment logs used to train the delay risk model.
     - `PurchaseOrder` & `PurchaseOrderProposal`: Procurement orders and automated AI reorder proposals.
     - `AmbiguityRecord` & `ClarificationRecord`: Stores analyzed prompts, uncertainty scores, and user resolution history.
     - `AuditLog`: Immutable ledger of every critical system event.

3. **`backend/app/services/ambiguity_service.py`**
   - **NLP Parser**: Tokenizes user queries. Evaluates whether a sentence contains vague referential pronouns without clear antecedents (`this`, `that`, `it`), broad lexical terms (`urgent`, `critical`), or missing date/numerical ranges.
   - **Uncertainty Score Formula**:
     $$\text{Score} = \text{Base Ambiguity Weight} \times (1.0 + 0.3 \times \text{Missing Entity Penalty}) \times 100$$
   - **Benchmark Test Suite**: Includes a built-in benchmark dataset (`AMBIGUITY_BENCHMARK_DATASET`) covering test prompts from `BM-01` to `BM-10` to measure precision and recall.

4. **`backend/app/services/allocation_service.py`**
   - **Function**: `run_allocation(db, policy)`
   - **Logic**:
     1. Clears existing soft allocations for open orders.
     2. Queries on-hand inventory balances and confirmed incoming purchase orders.
     3. Sorts customer orders deterministically by CRD, priority tier, and creation timestamp.
     4. Steps through orders one by one. For each requirement, checks remaining unallocated inventory:
        - If `remaining >= required`: creates `Allocation(status="FULL")`.
        - If `remaining > 0` but `< required`: creates `Allocation(status="PARTIAL")` and flags customer order as `PARTIALLY_FULFILLED`.
        - If `remaining == 0`: flags order as `UNFULFILLED` and triggers automatic PO proposal recommendation.

5. **`backend/app/services/risk_service.py`**
   - **Function**: `_fit_delay_model(db)` and `evaluate_order_risk(db, order)`
   - Uses `scikit-learn` `LogisticRegression` to calculate delay probabilities for incoming purchase orders based on supplier history, order volume, and transit lead time. Combines delay probability with material shortage status to classify each customer order into `LOW RISK`, `MEDIUM RISK`, or `HIGH RISK`.

6. **`backend/app/services/ai_agent_service.py`**
   - **Function**: `process_agent_turn(db, conversation_id, user_message, user)`
   - Parses user intent. If the query asks for inventory levels, shortages, costs, or order risks, it executes local backend tool functions against the SQLite database. Formats the data and returns the grounded answer with zero hallucination.

---

### 3.2 Frontend Architecture (`frontend/src/`)

```
frontend/src/
├── App.tsx                          # Root router, role-protected routes, Global Context
├── main.tsx                         # React entrypoint
├── index.css                        # Tailwind CSS v4 styling & dark mode definitions
├── vite-env.d.ts                    # TypeScript Vite environment definitions
├── types/
│   └── index.ts                     # TypeScript interfaces for API models & state
├── lib/
│   ├── api.ts                       # Fetch interceptor, Bearer token injection, error handling
│   └── auth.tsx                     # AuthContext, login, logout, role switcher, profile state
├── components/
│   ├── layout/
│   │   └── AppShell.tsx             # Responsive sidebar, top header, breadcrumbs, theme switcher
│   └── ui/
│       ├── DesignSystem.tsx         # Atoms: Button, Card, Badge, Table, Modal, KPI Stat
│       ├── FloatingCopilot.tsx      # Docked bottom-right "Ask Me Anything" Copilot modal
│       ├── Logo.tsx                 # StockPilot SVG logo with animated glow and typography
│       └── OnboardingModal.tsx      # Interactive feature tour for first-time users
└── pages/
    ├── LoginPage.tsx                # Auth portal with 1-Click Role Switcher (Admin, Manager, Planner, etc.)
    ├── OverviewPage.tsx             # Executive command center with high-level KPI cards and alerts
    ├── InventoryPage.tsx            # Material directory, stock health indicators, filter by category
    ├── MaterialDetailsPage.tsx      # Drill-down into specific SKU: stock curve, suppliers, BOM links
    ├── OrdersPage.tsx               # Customer sales orders list with CRD dates and risk badges
    ├── OrderDetailsPage.tsx         # Detailed order view: BOM allocation tree, delivery timeline
    ├── PurchaseOrdersPage.tsx       # Active POs and automated AI PO proposals awaiting approval
    ├── PurchaseOrderDetailsPage.tsx # PO drill-down with line items and delivery status
    ├── SuppliersPage.tsx            # Vendor scorecard: on-time delivery %, lead time variance
    ├── AllocationPlannerPage.tsx    # Interactive allocation matrix: view and trigger allocation runs
    ├── DeliveryRiskPage.tsx         # Risk heatmaps and scikit-learn delay probability curves
    ├── RecommendationsPage.tsx      # AI Prescriptive cards: Simulate, Create PO, Resolve, Dismiss
    ├── AmbiguityResolutionPage.tsx  # Interactive NLP playground: test vague prompts, see rewrites
    ├── EventMonitorPage.tsx         # Realtime procurement event stream and webhook logger
    ├── AnalyticsPage.tsx            # Inventory valuation, turnover ratio, stockout trend charts
    ├── AICopilotPage.tsx            # Full-page dedicated AI copilot workspace
    ├── AlertsPage.tsx               # Centralized exception notifications and threshold triggers
    ├── UserManagementPage.tsx       # Admin panel for user provisioning and role assignment
    ├── ProfilePage.tsx              # Current user profile, active role, and session metadata
    └── SettingsPage.tsx             # System parameters: allocation policy, safety stock rules
```

#### Detailed Breakdown of Key Frontend Components:

1. **`frontend/src/components/layout/AppShell.tsx`**
   - **Responsibility**: Provides the responsive application frame.
   - **Features**:
     - Sidebar with categorized navigation links (Operations, Intelligence, Governance).
     - Global Topbar showing current page title, active environment status, system notifications dropdown, theme toggle (Dark / Light), and user profile badge.
     - Role quick-switch dropdown in the user menu allowing instant testing of different personas without logging out.

2. **`frontend/src/components/ui/FloatingCopilot.tsx`**
   - **Responsibility**: Floating widget docked at the bottom-right of every platform view.
   - **Features**:
     - Can be toggled open, minimized, or closed.
     - Contains quick prompt chips: _"Which items are at critical stockout risk?"_, _"Show pending PO proposals"_, _"Calculate inventory shortage"_.
     - Connects directly to `/api/intelligence/copilot/message` to retrieve live database answers.

3. **`frontend/src/pages/AmbiguityResolutionPage.tsx`**
   - **Responsibility**: Demonstrates the Ambiguity Resolution Engine.
   - **Features**:
     - Interactive input bar where operators type queries or click pre-loaded benchmark chips.
     - When evaluated, renders:
       - Uncertainty Gauge: Low (Green), Moderate (Amber), High (Red).
       - Detected Category tag (`REFERENTIAL`, `LEXICAL`, `SCOPE`, etc.).
       - Clarifying Question and 1-Click Prompt Rewrites.
     - Historical resolution log table showing past queries and their resolution status.

4. **`frontend/src/pages/RecommendationsPage.tsx`**
   - **Responsibility**: Displays proactive prescriptive intelligence.
   - **Features**:
     - Clean, card-based layout with top metadata (Priority, Impact, SKU Code), middle problem description, and bottom action bar.
     - **Simulate Modal**: Shows a safe preview of inventory balance before and after executing the recommendation.
     - **Create PO Modal**: Allows human-in-the-loop approval of PO proposals with supplier selection and MOQ alignment.
     - **Resolve Modal**: Confirms resolution with audit notes.
     - **Dismiss Modal**: Dismisses non-critical recommendations.

5. **`frontend/src/pages/LoginPage.tsx`**
   - **Responsibility**: Authentication portal.
   - **Features**:
     - Standard email and password login form.
     - **1-Click Demo Persona Switcher**: 5 buttons at the bottom for **Admin**, **Plant Manager**, **Inventory Planner**, **Procurement Officer**, and **Viewer**. Clicking any button instantly logs in with the appropriate credentials and permissions.

---

## 4. Mathematical & Algorithmic Formulations

For technical reviews and thesis defense, here is the exact mathematical foundation implemented in the codebase:

### 4.1 Logistic Regression Supplier Delay Model

The delay risk $P(\text{Delayed})$ for an incoming supplier shipment is computed as:
$$z = \beta_0 + \beta_1 \cdot \text{LeadTime} + \beta_2 \cdot \left(\min\left(5.0, \frac{\text{Quantity}}{100.0}\right)\right) + \beta_3 \cdot \mathbb{I}(\text{HistoricalDelay} > 2)$$
$$P(\text{Delayed}) = \sigma(z) = \frac{1}{1 + e^{-z}}$$

Where:

- $\beta$ coefficients are trained via maximum likelihood estimation in `risk_service.py`.
- If $P(\text{Delayed}) \ge 0.60$, the system elevates the affected order to `HIGH RISK`.

### 4.2 Priority-Weighted Multi-Constraint Allocation Algorithm

Given a set of customer orders $\mathcal{O} = \{o_1, o_2, \dots, o_m\}$ and available inventory balance $B_k$ for material $k$:

1. **Ordering Function**:
   $$\text{Rank}(o) = \left( \text{CRD}(o), \quad \text{TierWeight}(o), \quad t_{\text{created}}(o) \right)$$
   Where $\text{TierWeight} \in \{\text{STRATEGIC}: 1, \text{ENTERPRISE}: 2, \text{STANDARD}: 3\}$.
2. **Allocation Loop**:
   For each order $o \in \text{sort}(\mathcal{O})$ and requirement $R_{o,k}$:
   $$\text{Allocated}_{o,k} = \min\left( R_{o,k}, \quad B_k - \sum_{j < o} \text{Allocated}_{j,k} \right)$$
   $$\text{Shortfall}_{o,k} = R_{o,k} - \text{Allocated}_{o,k}$$

### 4.3 Ambiguity Uncertainty Scoring

The uncertainty score $U \in [0, 100]$ is computed as:
$$U = \min\left(100, \quad w_{\text{base}} + w_{\text{pronoun}} \cdot N_{\text{vague}} + w_{\text{missing\_entity}} \cdot \mathbb{I}(\text{Entity} = \emptyset) + w_{\text{syntax}} \cdot \mathbb{I}(\text{VerbOnly})\right)$$
Where:

- Bare demonstrative pronouns (`this`, `that`, `it`) assign $w_{\text{base}} = 85$.
- Lexical adjectives (`urgent`, `critical`) without thresholds assign $w_{\text{base}} = 70$.

---

## 5. User Roles & 1-Click Credentials Matrix

| Role                    | Email                   | Password     | Primary Permissions & Scope                                                                                 |
| :---------------------- | :---------------------- | :----------- | :---------------------------------------------------------------------------------------------------------- |
| **Admin**               | `admin@stockpilot.ai`   | `admin123`   | Full access: user provisioning, system parameters, audit log inspection, all pages.                         |
| **Plant Manager**       | `manager@stockpilot.ai` | `manager123` | Operations focus: dashboard KPIs, production bottleneck resolution, allocation runs, risk analysis.         |
| **Inventory Planner**   | `planner@stockpilot.ai` | `planner123` | Material focus: safety stock configuration, simulation execution, recommendation review, ambiguity testing. |
| **Procurement Officer** | `buyer@stockpilot.ai`   | `buyer123`   | Purchasing focus: PO proposal approval, vendor scorecards, supplier lead-time management.                   |
| **Viewer**              | `viewer@stockpilot.ai`  | `viewer123`  | Read-only access: view dashboards, reports, and inventory balances; cannot mutate state.                    |

> **Presentation Tip:** On the login screen (`/login`), simply click any of the 5 role badges at the bottom to log in instantly with that role.

---

## 6. Live Presentation Demo Script (Step-by-Step)

Follow this 5-minute, high-impact demonstration sequence designed to impress judges, investors, or professors:

### Minute 0:00 – 0:45: The Hook & Role-Based Login

- **Action**: Navigate to `http://127.0.0.1:5179/login`.
- **Narration**: _"In manufacturing, ERP systems tell you what went wrong yesterday. StockPilot AI predicts what will go wrong tomorrow and fixes it before production lines stop. Notice our 1-click persona switcher. Let's log in as the Plant Manager."_
- **Click**: Click the **Plant Manager** button. The dashboard loads immediately.

### Minute 0:45 – 1:30: Executive Pulse & Daily Briefing

- **Action**: Show the top of the **Overview** page.
- **Narration**: _"Upon login, StockPilot's Role-Adaptive Briefing Engine scans our database and tells the Plant Manager exactly what needs attention: 3 materials in critical shortage, 4 customer orders at risk of missing delivery dates, and 2 open purchase proposals."_
- **Highlight**: Point out the live KPI cards: Inventory Health Index, At-Risk Orders, and Allocation Efficiency.

### Minute 1:30 – 2:45: The Ambiguity Engine ("Money Moment")

- **Action**: Navigate to **Ambiguity** in the sidebar.
- **Narration**: _"One of the greatest sources of supply chain error is vague human communication. Watch what happens when an operator types: `what is the cost of this`."_
- **Action**: Type `what is the cost of this` and click **Analyze Query**.
- **Show Result**:
  - Ambiguity Detected: **TRUE**
  - Category: **REFERENTIAL**
  - Uncertainty Score: **85/100 (HIGH)**
  - Clarifying Question: _"Which item or purchase order do you mean by 'this'?"_
  - One-click prompt rewrites appear below.
- **Narration**: _"Rather than guessing or crashing, StockPilot detects the missing entity, scores the uncertainty, and guides the operator to a valid, verifiable query."_

### Minute 2:45 – 3:45: Actionable Recommendations & Simulation

- **Action**: Navigate to **Recommendations**.
- **Narration**: _"Here, StockPilot doesn't just alert us to shortages; it provides actionable, guarded workflows."_
- **Action**:
  1. Click **Simulate** on a critical recommendation card.
  2. Point out the modal: _"Notice the zero-risk sandbox simulation showing stock before and after."_ Close modal.
  3. Click **Create PO**. Show the draft PO proposal with supplier MOQ auto-calculated.
  4. Click **Confirm & Create PO Proposal**.

### Minute 3:45 – 4:30: The Floating AI Copilot ("Ask Me Anything")

- **Action**: Click the **StockPilot AI Copilot** button docked at the bottom-right corner.
- **Narration**: _"At any time on any screen, operators have a persistent AI Copilot. It does not hallucinate because it uses grounded tool-calling directly against our live database."_
- **Action**: Click the quick prompt _"Which items are at critical stockout risk?"_.
- **Show Result**: Copilot returns exact SKU numbers, on-hand balances, and safety stock thresholds.

### Minute 4:30 – 5:00: Summary & Conclusion

- **Narration**: _"StockPilot AI bridges the gap between machine learning predictions and deterministic enterprise execution. It makes supply chains resilient, auditable, and autonomous. Thank you, and I welcome any questions."_

---

## 7. Judge & Investor Q&A Defense Guide

Use these authoritative answers to handle technical questions during the Q&A session:

#### Q1: "Why not just use ChatGPT or Claude directly?"

> **Answer**: _"General LLMs have no access to private enterprise ERP databases and are prone to hallucinations. In supply chain, hallucinating a lead time or part number causes severe production halts. StockPilot AI decouples NLP reasoning from execution: LLM tools only perform read queries against structured relational models, and all allocation and PO math is handled by deterministic Python engines."_

#### Q2: "How does the Ambiguity Resolution Engine work under the hood?"

> **Answer**: _"It combines AST token parsing, Spacy dependency trees, and a heuristic uncertainty scoring algorithm. It evaluates whether a query contains bare demonstratives ('this', 'that', 'it') lacking antecedents, unquantified adjectives ('urgent', 'important'), or missing time intervals. It scores uncertainty from 0 to 100 and suggests explicit rewrites before any transaction occurs."_

#### Q3: "What machine learning models are used?"

> **Answer**: _"For supplier delivery risk prediction, we implement an explainable Scikit-Learn Logistic Regression model trained on historical shipment delays, vendor lead times, and order volume ratios. For inventory allocation, we use an operations research multi-constraint priority algorithm rather than a black-box model to ensure 100% auditable mathematical reproducibility."_

#### Q4: "How does this integrate with legacy ERPs like SAP or Oracle?"

> **Answer**: _"StockPilot AI exposes standard REST endpoints and an asynchronous Webhook / Event Ingestion layer (`/api/procurement_events`). It can run as an intelligent sidecar or copilot on top of existing SAP S/4HANA or NetSuite databases via scheduled ETL or realtime change-data-capture (CDC) pipelines."_

#### Q5: "Is the system secure and auditable?"

> **Answer**: _"Yes. Every state change—from recommendation simulations to PO creation and ambiguity resolution—is recorded in an immutable `AuditLog` table with user IDs, timestamps, roles, and rationale, providing complete SOX and ISO compliance."_

---

## 8. Verification & Quick Command Reference

- **Frontend URL**: `http://127.0.0.1:5179`
- **Backend API URL**: `http://127.0.0.1:8000`
- **Swagger API Docs**: `http://127.0.0.1:8000/docs`

### Build & Dev Commands:

```bash
# Run backend (with hot reload enabled)
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Rebuild and test frontend
cd frontend
npm run build
```

---

_End of Master Platform Notes — StockPilot AI_


---

## 9. Intuitive UI/UX Redesign — Built for Everyday Factory Operators

### Core Design Philosophy
To ensure factory managers, inventory controllers, buyers, and executives can operate the platform **without requiring technical training**, the UI strictly adheres to **human-computer interaction best practices**:

```
+-------------------------------------------------------------------------------------------------+
|                                 INTUITIVE UI/UX REDESIGN MAP                                    |
+-------------------------------------------------------------------------------------------------+
|                                                                                                 |
|  [ MAIN MENU ]                 [ SMART TOOLS ]                      [ MANAGEMENT ]              |
|   1. Home                       7. Stock Forecast                    11. Reports                |
|   2. Inventory                  8. Solve Delivery Problems           12. Activity History        |
|   3. Customer Orders            9. What-if Simulator                 13. Settings               |
|   4. Delivery Problems         10. AI Assistant                                                 |
|   5. Purchase Orders                                                                            |
|   6. Suppliers                                                                                  |
+-------------------------------------------------------------------------------------------------+
|                                                                                                 |
|  [ HOME DASHBOARD: The Single Critical Question ]                                               |
|   "Is everything running properly, or does something need my attention today?"                  |
|                                                                                                 |
|  1. Welcome Section & Operational Pulse:                                                        |
|     - Time-aware greeting ("Good morning, Manager") with current calendar date                  |
|     - Global Status Banner: Instantly flags whether action is needed or all systems are healthy |
|                                                                                                 |
|  2. The 4 Large Business Health Cards:                                                          |
|     - CARD 1: Customer Orders ("Orders currently being processed")                              |
|     - CARD 2: Stock Availability ("Check if you have enough materials to make products")       |
|     - CARD 3: Delivery Problems ("Orders at risk of missing customer delivery deadlines")       |
|     - CARD 4: Purchase Orders ("Materials currently in transit or awaiting buyer approval")     |
|                                                                                                 |
|  3. What Needs Your Attention Right Now (Action Center):                                        |
|     Every operational warning explains in plain English:                                        |
|     - WHAT HAPPENED: "Steel Sheet (SS-402) is running low"                                      |
|     - WHY IT HAPPENED: "Supplier delivery delayed by 4 days while Order ORD-1089 needs 150 kg" |
|     - AFFECTED ORDERS: "ORD-1089 (Apex Industrials)"                                            |
|     - WHAT TO DO: Direct 1-Click button: [ Solve This Problem ] or [ Create Purchase Order ]    |
|     - RESOLUTION STATUS: Clear visual indicators (🔴 Needs Action, 🟡 In Progress, 🟢 Done)     |
|                                                                                                 |
+-------------------------------------------------------------------------------------------------+
```

### The 10 Principles Enforced in Code:
1. **One Screen = One Clear Purpose**: Each page has a single unambiguous goal.
2. **Simple English Over Jargon**: Replaced cryptic terms like *"CRD Lead Time Deficit Variance"* with *"Customer delivery is expected to be 3 days late"*.
3. **Important Information First**: The top of the Home Dashboard immediately answers whether anything is broken.
4. **Actionable Alerts**: Every warning includes a 1-click button to execute or preview the solution.
5. **Universal Color Language**:
   - 🟢 **Green**: Healthy, on schedule, sufficient buffer.
   - 🟡 **Orange / Amber**: Warning, thin buffer, reorder soon, monitor closely.
   - 🔴 **Red**: Urgent problem, delivery at risk, out of stock.
6. **No Complicated Tables**: Tables are replaced with scannable, mobile-responsive card grids.
7. **Visual Indicators Over Paragraphs**: Colored status dots and progress gauges communicate state in 1 second.
8. **Simple 13-Item Navigation**: Three logical tiers without confusing nested flyout menus.
9. **Minimum Clicks to Action**: Common tasks (e.g. creating a draft PO or testing an instruction) take 1 click.
10. **Zero Training Required**: Self-descriptive labels ensure new plant floor operators understand the system immediately.


---

## 7. Solve Delivery Problems & Verified Operational Workflows

### Architecture of the Problem Solving Engine (`problem_solving_service.py`)

The **Solve Delivery Problems** module upgrades traditional static recommendation displays into an **active operational decision-and-execution engine**. Every recommendation is grounded in real-time inventory balances, customer order demand, supplier performance metrics, and strict business invariants.

```
+--------------------------------------------------------------------------------------------------+
|                          SOLVE DELIVERY PROBLEMS OPERATIONAL ARCHITECTURE                        |
+--------------------------------------------------------------------------------------------------+
                                                 |
         [ USER INTERFACE ]                      |                 [ BACKEND SERVICE ]
  RecommendationsPage.tsx / OrderDetailsPage.tsx |             problem_solving_service.py
                                                 |
   +---------------------------------------+     |      +------------------------------------------+
   | 1. Create PO Proposal Modal           |     |      | calculate_material_shortage()            |
   |    - Live Shortage Breakdown          |---->|----->|  - Net Availability Formula              |
   |    - Supplier Comparison Table        |     |      |  - Safety Stock & Pending Order Deduct   |
   |    - Duplicate Proposal Warning       |     |      |  - Historical On-Time % Ranking          |
   +---------------------------------------+     |      +------------------------------------------+
                                                 |                           |
   +---------------------------------------+     |      +------------------------------------------+
   | 2. Non-Mutating Simulation Modal      |     |      | generate_recommendation_simulation()     |
   |    - Side-by-Side Comparison Table    |---->|----->|  - 4 Distinct Scenarios Preview          |
   |    - Impact Analysis & Delays         |     |      |  - 100% In-Memory (Zero DB Mutations)    |
   +---------------------------------------+     |      +------------------------------------------+
                                                 |                           |
   +---------------------------------------+     |      +------------------------------------------+
   | 3. Problem Verification / Mark Done   |     |      | verify_recommendation_resolution()       |
   |    - Blocks False Resolution          |---->|----->|  - Enforces Shortage Coverage Check      |
   |    - Displays Shortage/In-Transit     |     |      |  - Status: SHORTAGE_EXISTS, WAITING_...  |
   |    - Documented Manual Override       |     |      |  - Immutable Audit Log Record            |
   +---------------------------------------+     |      +------------------------------------------+
                                                 |                           |
   +---------------------------------------+     |      +------------------------------------------+
   | 4. Extend Customer Request Date (CRD) |     |      | extend_customer_order_crd()              |
   |    - Before & After Risk Comparison   |---->|----->|  - Recalculates Schedule Buffer & Risk   |
   |    - Preserves Unfulfilled Shortage   |     |      |  - Plain-English Feasibility Statement   |
   +---------------------------------------+     |      +------------------------------------------+
```

---

### Core Mathematical Formulations

#### 1. Net Inventory Availability
$$\text{Net Availability} = \text{On-Hand} + \text{Confirmed Incoming} - \text{Allocated}$$

#### 2. Deterministic Purchase Quantity Formula
To eliminate arbitrary default order quantities (e.g., hardcoded 50 units):
$$\text{Purchase Quantity} = \max\Big(0, \; (\text{Unallocated Demand} + \text{Safety Stock}) - (\text{On-Hand} + \text{Confirmed Incoming} + \text{Pending Proposals} - \text{Allocated})\Big)$$

#### 3. Supplier Comparison & Ranking
Suppliers for the required material are dynamically ranked using:
1. **Primary Supplier Designation** (Preferred contract vendor).
2. **Historical On-Time Delivery Rate**:
   $$\text{On-Time Rate} = \frac{\text{Total Deliveries} - \text{Delayed Deliveries}}{\text{Total Deliveries}} \times 100\%$$
3. **Standard Lead Time (Days)** and **Unit Cost ($)**.

#### 4. Non-Mutating Simulation Invariant
All simulation evaluations execute entirely in memory against transient Python dictionaries. The backend creates zero rows in `purchasing_proposals`, updates zero balances in `inventory_balances`, and commits no transactions during simulation runs.

---

### End-to-End Procurement Lifecycle

```
[ Material Shortage Detected ]
               │
               ▼
[ Create PO Proposal ] ──▶ Status: PENDING APPROVAL (Net Shortage Computed)
               │
               ▼
[ Manager Approves Proposal ] ──▶ Confirmed PO Created ──▶ Confirmed Incoming Stock Incremented Once
               │
               ▼
[ Goods Receipt: Partial or Full ]
   ├── Partial (e.g., 15/25): Status = PARTIALLY_RECEIVED, On-Hand +15, Incoming -15
   └── Full (e.g., 10/10):    Status = RECEIVED, On-Hand +10, Incoming -10
               │
               ▼
[ Duplicate Receipt Prevented ] ──▶ Rejects duplicate delivery events with ValueError
               │
               ▼
[ Automatic Re-Allocation ] ──▶ Physical inventory allocated to orders; risks recalculated
```

---

### The 7 Live Demo Playbooks (Presentation Ready)

#### Demo 1: Create PO Proposal with Mathematical Shortage Calculation
- **Navigation**: Click **Solve Delivery Problems** (or `/recommendations`) in the sidebar.
- **Action**: Locate recommendation for `RM-202` (or click `Create PO Proposal`).
- **What is Demonstrated**:
  1. System extracts exact shortage: shows On-hand, Confirmed Incoming, and Allocated stock.
  2. The proposed quantity is mathematically exact (e.g., 45 units), replacing any arbitrary defaults.
  3. Supplier comparison cards display Primary vs Alternative vendors with unit cost, lead time, and historical on-time delivery percentages.
  4. Anti-duplicate alert: If a pending proposal already exists, the modal flags it with proposal code and prevents redundant ordering.
- **Result**: Proposal created in `Pending Approval` status; toast displays proposal number and deep-link.

#### Demo 2: Safe Non-Mutating Simulation
- **Navigation**: On any recommendation card, click **Simulate Impact**.
- **What is Demonstrated**:
  1. Displays the current situation, proposed corrective action, and expected results.
  2. Side-by-side comparison table showing: Schedule Buffer (Days), Delivery Risk, Stockout Probability, Total Delayed Orders, Projected Ship Date, and Additional Cost.
  3. Scenario toggle buttons: **No Action**, **Purchase from Primary**, **Expedited / Alternative Supplier**, and **Extend Customer Deadline**.
  4. Live verification: Database balances and orders remain 100% unaltered.

#### Demo 3: Preventing False Resolution (The Tick Button)
- **Navigation**: On an active shortage recommendation, click the green **Tick / Resolve** button.
- **What is Demonstrated**:
  1. System executes live verification across inventory balances, in-transit POs, and open customer orders.
  2. If shortage exists or materials are still in transit, resolution is blocked:
     - Message: *"This problem has not been resolved yet. Purchase order is confirmed, but materials have not yet arrived at the warehouse."*
  3. Displays current status (e.g., `Waiting for Material` or `Shortage Still Exists`).
  4. Shows optional documented manual override requiring a mandatory audit reason and evidence note.

#### Demo 4: Extending Customer Request Date (CRD) with Before & After Impact
- **Navigation**: Click **Customer Orders** -> Select Order `ORD-1005` (or `/orders/ORD-1005`).
- **Action**: Click **Extend Delivery Date (CRD)**.
- **What is Demonstrated**:
  1. Select a new date (e.g., +10 days).
  2. System recalculates schedule buffer and risk level in real-time.
  3. Before & After Impact Card appears displaying:
     - Original CRD vs New CRD.
     - Schedule Buffer Before (e.g., +2d) vs After (e.g., +12d).
     - Delivery Risk transition (e.g., `AT RISK` -> `ON TRACK`).
  4. Crucial Business Rule: Extending CRD does **not** falsely clear material shortages; if physical parts are missing, shortage alerts remain active.

#### Demo 5: Full Procurement Lifecycle (Proposal -> Approval -> Receipt)
- **Navigation**: Click **Purchase Orders** in sidebar.
- **What is Demonstrated**:
  1. View pending proposal in `Pending Proposals` tab.
  2. Click **Approve** -> Proposal converts into a confirmed Purchase Order.
  3. Confirmed incoming inventory increases by the exact PO quantity.
  4. Click **Receive Goods**:
     - Test partial receipt (e.g., enter 15 out of 25 units). Status updates to `PARTIALLY_RECEIVED`.
     - Test final receipt (remaining 10 units). Status updates to `RECEIVED`.
     - Attempt duplicate receipt -> Clean error rejection: *"Purchase Order has already been fully received."*

#### Demo 6: Out-of-Stock Zero Inventory Procurement
- **Navigation**: Click **Inventory** -> Select a material with zero stock.
- **Action**: Click **Buy Required Material**.
- **What is Demonstrated**:
  1. System checks unfulfilled demand across all open customer orders.
  2. Adds target safety stock and subtracts existing supply pool.
  3. Generates purchase proposal directly mapped to the open customer orders.

#### Demo 7: Ambiguity-Aware Copilot Prompting
- **Navigation**: Click **AI Assistant** in sidebar or open the floating Copilot dock.
- **Action**: Type: *"Reorder low stock"* or *"Fix those orders"*.
- **What is Demonstrated**:
  1. Ambiguity Resolution Engine analyzes prompt tokens and triggers clarification chips.
  2. System identifies `SCOPE` ambiguity (which materials?) and `REFERENTIAL` ambiguity (which orders?).
  3. User clicks suggested clarification chip to safely execute grounded tool call.

---

### Verification Matrix (The 18 Mandatory Test Cases)

| Test ID | Test Case Description | Verified Behavior |
|---|---|---|
| **TC-01** | Mathematical Shortage Calculation | Uses `Net Availability = On-hand + Incoming - Allocated`; eliminates hardcoded 50. |
| **TC-02** | Zero Inventory Shortage Coverage | Accounts for total open order demand + safety stock when stock is 0. |
| **TC-03** | Supplier Lead Time & Cost Ranking | Compares unit costs, lead times, and calculates on-time delivery percentage. |
| **TC-04** | Anti-Duplicate Proposal Alert | Detects existing pending proposals for same material and prevents double-order. |
| **TC-05** | Proposal Status Initialization | Newly generated proposals strictly set to `Pending Approval` (never auto-confirmed). |
| **TC-06** | Proposal Database Integrity | Records material, supplier, unit cost, total cost, and related customer order IDs. |
| **TC-07** | Proposal Approval Execution | Converts proposal to confirmed PO and increments confirmed incoming stock once. |
| **TC-08** | Partial Goods Receipt | Supports receiving partial quantities; marks PO `PARTIALLY_RECEIVED`. |
| **TC-09** | Full Goods Receipt | Completes remaining balance; marks PO `RECEIVED`; updates actual delivery date. |
| **TC-10** | Balance Transition on Receipt | Deducts from confirmed incoming stock and increases physical on-hand stock. |
| **TC-11** | Duplicate Receipt Prevention | Throws `ValueError` and creates audit alert if received PO is delivered again. |
| **TC-12** | Post-Receipt Allocation Re-Run | Automatically triggers deterministic allocation to fulfill pending orders. |
| **TC-13** | CRD Date Extension & Audit Log | Saves new date, records previous date, user ID, and change reason in audit log. |
| **TC-14** | CRD Extension Risk Recalculation | Recalculates schedule buffer and projected delivery date without clearing shortages. |
| **TC-15** | Non-Mutating Simulation Sandbox | Computes 4 scenario projections in-memory with zero DB writes or status mutations. |
| **TC-16** | Simulation Side-by-Side Metrics | Returns before-and-after comparison table across buffer, risk, delay, and cost. |
| **TC-17** | False Resolution Prevention | Blocks tick button if material shortage or in-transit delivery remains unresolved. |
| **TC-18** | Documented Manual Override | Requires manager confirmation and explanation to override resolution check. |
