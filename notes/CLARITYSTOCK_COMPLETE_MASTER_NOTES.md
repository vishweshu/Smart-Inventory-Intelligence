# ClarityStock AI — Complete Platform Master Notes & Presentation Dossier

> **Platform Version:** ClarityStock AI v2.4 (Enterprise Edition)  
> **Source Repository:** [Smart-Inventory-Intelligence](https://github.com/vishweshu/Smart-Inventory-Intelligence)  
> **Tech Stack:** React 18, TypeScript, Tailwind CSS, Vite, Python 3.11, FastAPI, SQLAlchemy, SQLite, Scikit-Learn, SciPy

---

## 1. Executive Summary & Core Value Proposition

### The Problem in Discrete Manufacturing
Discrete manufacturers and supply chain enterprises lose millions of dollars every year due to **preventable stockouts, sudden supplier delivery delays, and human ambiguity in procurement**.
* **Traditional ERPs (SAP, Oracle, NetSuite):** Passive data warehouses. They report delays *after* the customer calls to complain or the factory floor goes idle.
* **Generic AI Chatbots (ChatGPT wrappers):** Hallucinate material quantities, fabricate lead times, and lack deterministic constraints, making them dangerous for regulated manufacturing.
* **Human Ambiguity in Procurement:** Operational teams write informal requests (e.g., *"Reorder those parts right away"*). Conventional systems either crash or trigger erroneous multi-thousand-dollar purchase orders.

### The ClarityStock AI Solution
**ClarityStock AI** is a predictive, ambiguity-aware inventory intelligence platform. It fuses **explainable machine learning (Scikit-Learn Logistic Regression)**, **natural language syntax parsing (AST token classification & uncertainty scoring)**, and **strictly deterministic operations research algorithms (CRD-first multi-constraint allocation)** with a modern, responsive web application and **real-time highway GPS logistics tracking**.

```
+--------------------------------------------------------------------------------------------------+
|                                  CLARITYSTOCK AI ARCHITECTURE                                    |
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
  |  - Actionable Recommendation Cards    |      |      |  - /api/tracking (Live GPS Corridors)    |
  +---------------------------------------+      |      +------------------------------------------+
                     |                           |                           |
                     v                           |                           v
  +---------------------------------------+      |      +------------------------------------------+
  | Client State & Utilities              |      |      | Core Intelligence & Business Services    |
  |  - AuthContext (JWT + Role State)     |      |      |  - ambiguity_service.py (NLP AST Parser) |
  |  - apiFetch Client (Bearer Intercept) |      |      |  - risk_service.py (Logistic Regression) |
  |  - 1-Click Role Switcher              |      |      |  - allocation_service.py (Deterministic) |
  |  - React Portal Modals (z-[9999])     |      |      |  - tracking_service.py (GPS Waypoints)   |
  +---------------------------------------+      |      +------------------------------------------+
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

## 2. Core Mathematical Invariants (No Guesswork)

### 1. Net Inventory Availability
$$\text{Net Availability} = \text{On-Hand} + \text{Confirmed Incoming} - \text{Allocated}$$
* An order is only safe if Net Availability $\ge 0$.
* Confirmed Incoming only counts if the Purchase Order is verified and confirmed.

### 2. Schedule Buffer & Projected Delivery Date
$$\text{Projected Ship Date} = \text{Bottleneck Ready Date} + \text{Production Days} + \text{Shipping Lead Days}$$
$$\text{Schedule Buffer} = \text{Customer Requested Date (CRD)} - \text{Projected Ship Date}$$
* $\text{Buffer} \ge 0 \implies \text{On Schedule (e.g. +2 days ahead)}$.
* $\text{Buffer} < 0 \implies \text{Delayed Risk (e.g. -2 days late)}$.

### 3. The "Latest Safe Procurement Date" Countdown
$$\text{Latest Safe Procurement Date} = \text{CRD} - \text{Production Duration} - \text{Shipping Duration} - \text{Max Supplier Lead Time}$$
$$\text{Countdown Days} = \text{Latest Safe Procurement Date} - \text{Today}$$
* Alerts planners when they have a finite number of days (e.g. 3 days remaining) to issue a PO before an order becomes permanently impossible to fulfill on time.

### 4. Deterministic Purchase Quantity Formula
$$\text{Purchase Quantity} = \max\Big(0, \; (\text{Unallocated Demand} + \text{Safety Stock}) - (\text{On-Hand} + \text{Confirmed Incoming} + \text{Pending Proposals} - \text{Allocated})\Big)$$
* Completely eliminates hardcoded or arbitrary reorder quantities.

---

## 3. The 8 Intelligence Pillars (Where is the AI?)

1. **Ambiguity Resolution Engine (`ambiguity_service.py`):**
   * Token and syntactic parser analyzing natural language queries.
   * Categorizes ambiguity into 7 types: *Referential, Lexical, Scope, Temporal, Numerical, Conditional, Structural*.
   * Computes an Uncertainty Score (0–100) and displays interactive clarification chips before allowing risky actions.
2. **Logistic Regression Delay Predictor (`risk_service.py`):**
   * Scikit-Learn binary classifier trained chronologically on historical deliveries.
   * Features: standard lead time, order quantity ratio, historical supplier delay rate, delay variance ($\sigma$), and cyclical seasonal features ($\sin(2\pi \cdot \text{month}/12)$).
3. **Stockout & Run-Out Forecaster (`forecasting_service.py`):**
   * Computes historical burn rates and projects exact Days-of-Supply Remaining (DoSR).
   * Generates early warning threshold alarms when buffer slips below safety stock levels.
4. **Deterministic Allocation Planner (`allocation_service.py`):**
   * Multi-constraint allocation engine ranking orders by CRD date or VIP Customer Tier.
   * Prevents double-allocation across line items; reproducible mathematical guarantees.
5. **Tool-Calling Database Copilot (`ai_agent_service.py`):**
   * Natural language copilot that interacts strictly via grounded, schema-constrained database query tools.
   * Zero hallucination: all answers reflect real-time SQL state.
6. **Actionable Recommendations Engine (`problem_solving_service.py`):**
   * Proactive anomaly detection generating diagnostic cards.
   * Features 4 action triggers: **Simulate Impact**, **Create PO Proposal**, **Resolve Problem**, and **Dismiss**.
7. **What-If Impact Simulation Engine:**
   * Non-mutating sandbox executing in-memory against transient state.
   * Projects side-by-side metrics across Schedule Buffer, Delivery Risk, Stockout Probability, and Expedited Surcharge.
8. **Live GPS Logistics & Highway Waypoint Tracker (`tracking_service.py`):**
   * Maps supplier dispatch cities (Jamshedpur, Pune, Chennai, Dahej, etc.) to highway corridors leading to Peenya Factory, Bengaluru.
   * Computes real-time truck waypoints, speed, transit delays, and updates order readiness dynamically.

---

## 4. Complete Application Sitemap & Navigation

| Route | Page Name | Primary Capability |
| :--- | :--- | :--- |
| `/` | **Operations Executive Overview** | High-level KPI dashboard, active critical alerts, daily stockout risks, and rapid-action shortcuts. |
| `/inventory` | **Inventory Balance Explorer** | Live On-Hand, Incoming, Allocated, and Net Availability balances across all raw materials. |
| `/inventory/:id` | **Material Detail & BOM View** | Deep-dive for a single SKU: BOM associations, burn rate chart, and supplier linkages. |
| `/orders` | **Customer Orders Management** | Customer sales orders with real-time CRD status, allocation status, and customer tiers. |
| `/orders/:id` | **Order Delivery Risk Inspector** | Detailed order view showing BOM allocation, schedule timeline, and "Extend CRD" simulator. |
| `/delivery-risk` | **Delivery Risk & Delays Dashboard** | Orders sorted by risk level (`CRITICAL`, `HIGH RISK`, `ON TRACK`) with countdown countdowns. |
| `/allocations` | **Tier-Aware Allocation Planner** | Rebalance scarce stock between Policy A (CRD-first) and Policy B (VIP Tier-First) with safe Simulation. |
| `/purchase-orders` | **Procurement & PO Proposals** | Track pending proposals, approved purchase orders, partial/full goods receipt, and transit status. |
| `/tracking` | **Live Logistics & GPS Tracker** | Real-time map/corridor tracking of inbound raw material trucks from industrial hubs to Peenya dock. |
| `/suppliers` | **Supplier Reliability Directory** | Scorecards, lead-time variance, on-time delivery rates, and Dispatch Location (GPS Origin) setup. |
| `/recommendations`| **Solve Delivery Problems** | Actionable prescriptions for order bottlenecks (simulate impact, create PO, verified resolve). |
| `/copilot` | **AI Inventory Copilot** | Conversational assistant powered by grounded SQL tools for natural-language supply chain analysis. |
| `/ambiguity` | **Ambiguity Resolution Workbench**| Interactive NLP testing console showing AST token analysis, ambiguity flags, and clarification chips. |
| `/analytics` | **Predictive Supply Analytics** | Historical supplier reliability distributions, lead-time trends, and inventory turnover KPIs. |
| `/events` | **Real-Time Event Monitor** | Live event log tracking webhook deliveries, stock movements, and system state transitions. |
| `/alerts` | **System Notifications Center** | Operational inbox for threshold breaches, delayed POs, and urgent procurement alerts. |
| `/settings` | **System Configuration & Rules** | Safety stock thresholds, default allocation policies, and API configurations. |
| `/users` | **User Management & RBAC** | Manage team members across Planner, Procurement, Warehouse, and Executive roles. |
| `/profile` | **Active Profile & Role Switcher**| Quick 1-click role switcher to demonstrate role-based permissions in real-time. |

---

## 5. Flagship Demonstration Playbook: Order `ORD-1005`

### The Scenario
* **Customer:** Meridian Automation (Tier 1 Enterprise Customer)
* **Sales Order:** `ORD-1005` (Promised Delivery: **2026-12-04**)
* **Factory Schedule:** 2 days production duration + 1 day outbound shipping = **3 days lead time**
* **Required Part:** Aerospace Aluminum Plate (`RM-102`)
* **Demand:** Requires 50 units. On-Hand: 20 units. **Shortage: 30 units.**
* **Supplier:** Apex Dynamics (Standard lead time: 7 days).

### Step-by-Step Live Walkthrough
1. **Show the Delay Prediction (`/delivery-risk`):**
   * Explain: If a PO is placed today (Nov 28), it takes 7 days to arrive (Dec 5). Factory needs 3 days to build and ship (Dec 8).
   * Promised delivery is Dec 4. ClarityStock flags `ORD-1005` as **CRITICAL: Expected to be 4 days late**.
2. **Open Recommendations (`/recommendations`):**
   * Locate recommendation `REC-1001` for `ORD-1005`.
   * Click **Simulate Impact** $\to$ Demonstrate side-by-side comparison (No Action vs Expedite Supplier vs Extend CRD).
   * Show that database values remain 100% untouched during simulation.
3. **Execute Procurement (`/purchase-orders`):**
   * Click **Create PO Proposal** $\to$ Show that system auto-calculates exactly 30 units (no hardcoded guesses).
   * Open `Purchase Orders` $\to$ Click **Approve Proposal** $\to$ PO converts to Confirmed PO.
   * Open `Tracking` (`/tracking`) or click **View Live Tracking** on the PO $\to$ View live truck location en route from Pune/Jamshedpur to Bengaluru.
4. **Receive Goods & Observe Auto-Resolution:**
   * Click **Receive Goods** on the PO.
   * On-hand inventory increases from 20 to 50. Confirmed incoming decrements.
   * Allocation engine runs: `RM-102` is allocated to `ORD-1005`.
   * Schedule Buffer updates to **+2 days ahead**. Risk status automatically clears to **ON TRACK**.

---

## 6. Tier-Aware Allocation Demo (`/allocations`)

### Talking Point to Present:
> *"When raw materials are scarce, ClarityStock ensures your most critical enterprise customers receive stock first, protecting key business relationships."*

1. Open `/allocations`.
2. Toggle between **"Earliest Delivery Date (CRD First)"** and **"VIP Customer Tier First"**.
3. Click **"Run Simulation (Preview)"** $\to$ Explain how Enterprise customers jump to the top of the queue without modifying database records.
4. Click **"Commit Allocation"** $\to$ Locks the new allocation in the live database, updating pick tickets for the warehouse.

---

## 7. Ambiguity Resolution Demo (`/ambiguity` or `/copilot`)

### Test Prompts to Demonstrate:
1. **Vague Prompt:** *"Reorder low stock immediately."*
   * **System Response:** Flags `SCOPE` ambiguity (Which materials?) and `LEXICAL` ambiguity (*"immediately"* is non-quantifiable).
   * Displays interactive chips: `[Reorder All Below Safety Stock]`, `[Reorder Only Critical RM-102]`.
2. **Referential Prompt:** *"What is the delay on that order?"*
   * **System Response:** Flags `REFERENTIAL` ambiguity (*"that order"*).
   * Displays chips listing active delayed orders: `[ORD-1005: Meridian Automation]`, `[ORD-1008: Orbit Dynamics]`.

---

## 8. Verified System Invariants & Test Coverage

| Test ID | System Invariant | Verified Behavior |
| :--- | :--- | :--- |
| **TC-01** | Mathematical Shortage Calculation | Uses `Net Availability = On-Hand + Incoming - Allocated`; zero hardcoded values. |
| **TC-02** | Anti-Duplicate Proposal Alert | Detects active pending proposals for the same material; prevents duplicate POs. |
| **TC-03** | Safe In-Memory Simulation | Evaluates scenarios without creating DB rows or modifying stock balances. |
| **TC-04** | False Resolution Prevention | Prevents clicking "Resolve" on shortages until physical stock has actually arrived. |
| **TC-05** | Atomic Goods Receipt | Increases On-Hand and decreases Confirmed Incoming in an atomic transaction; rejects duplicate receipts. |
| **TC-06** | Real-Time Highway GPS Corridors | Geocodes dispatch cities (Jamshedpur, Pune, Chennai, etc.) into live coordinates with highway waypoints. |
| **TC-07** | React Portal Modal Stacking | Modals render at `document.body` level (`z-[9999]`), eliminating CSS transform clipping. |

---

## 9. Key Presentation Scripts & Pitch FAQ

### Q: "Where is the AI in this project?"
> *"ClarityStock uses a hybrid intelligence architecture: explainable Scikit-Learn Logistic Regression for supplier delay risk, Spacy/AST token classifiers for ambiguity resolution, grounded database-tool LLM agents for natural language analytics, and deterministic Operations Research linear programming for material allocation."*

### Q: "Why not use ChatGPT directly?"
> *"Large language models cannot do deterministic supply chain math. If an LLM hallucinates an allocation of 100 bolts when only 70 exist, an entire manufacturing plant shuts down. ClarityStock uses AI where it excels—interpreting unstructured human language and finding patterns in historical delivery variance—while delegating all inventory allocations and financial transactions to strictly deterministic mathematical formulas."*

### Q: "What prevents accidental double ordering?"
> *"ClarityStock enforces human-in-the-loop approval governance. The AI only creates PO Proposals in `Pending Approval` status. Furthermore, the system checks for existing unapproved proposals and actively blocks redundant orders."*
