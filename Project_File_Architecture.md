# Project File Architecture Specification
## Smart Inventory Intelligence (ClarityStock AI)

> **Scope:** Recursive explanation of every important directory and file in the workspace.  
> **Written In:** Simple, clear English explaining purpose, dependencies, and role.

---

## 1. High-Level Folder Tree

```
ClarityStock AI/
├── backend/                        # Python FastAPI Backend & Machine Learning Services
│   ├── app/                        # Application Source Code
│   │   ├── api/                    # REST API Route Endpoints
│   │   │   ├── agents.py           # AI Assistant and Decision Agent Endpoints
│   │   │   ├── auth.py             # User Authentication & Token Routes
│   │   │   ├── intelligence.py     # Copilot, Ambiguity & Recommendations Routes
│   │   │   ├── operations.py       # Core Inventory, Orders & Tracking Routes
│   │   │   ├── predictive.py       # Delay Risk, ML Models & Forecasting Routes
│   │   │   └── procurement_events.py# Webhooks & Supply Chain Event Ingestion
│   │   ├── core/                   # Infrastructure & Configuration
│   │   │   ├── config.py           # Application Settings & Environment Config
│   │   │   ├── database.py         # SQLAlchemy Database Engine & Session Factory
│   │   │   ├── logging.py          # Unified Application Logger
│   │   │   └── security.py         # Password Hashing & JWT Token Generation
│   │   ├── models/                 # SQLAlchemy Relational Models (Database Tables)
│   │   │   ├── __init__.py         # Package Exporter
│   │   │   └── models.py           # 20+ Database Table Schemas & Constraints
│   │   ├── schemas/                # Pydantic Request/Response DTO Validation Schemas
│   │   │   └── schemas.py          # Strict Data Transfer Object Definitions
│   │   ├── services/               # Core Business Logic & AI Services
│   │   │   ├── ai_agent_service.py # Tool-Calling Conversational SQL Agent
│   │   │   ├── allocation_service.py# CRD & MILP Material Allocation Engine
│   │   │   ├── ambiguity_service.py# NLP AST Syntactic Ambiguity Resolution
│   │   │   ├── analytics_service.py# Historical Turnover & KPI Aggregator
│   │   │   ├── anomaly_service.py  # Statistical Inventory Anomaly Detection
│   │   │   ├── audit_service.py    # Immutable Audit Logging Service
│   │   │   ├── briefing_service.py # Role-Adaptive Executive Summary Generator
│   │   │   ├── decision_agent_service.py# Autonomous Inventory Decision Framework
│   │   │   ├── event_service.py    # System Event Dispatcher
│   │   │   ├── forecasting_service.py# Days-of-Supply & Burn Rate Predictor
│   │   │   ├── hai_service.py      # Human-Agent Interaction & Feedback Loop
│   │   │   ├── inventory_service.py# Physical Stock Balance Management
│   │   │   ├── llm_provider.py     # Resilient Fallback LLM / Heuristic Engine
│   │   │   ├── problem_solving_service.py# Diagnostic Recommendations & Simulation
│   │   │   ├── realtime_service.py # WebSocket & Event Stream Helper
│   │   │   ├── risk_service.py     # Logistic Regression Delay Classifier & CRD
│   │   │   └── tracking_service.py # Geospatial Highway GPS Corridor Tracker
│   │   ├── main.py                 # FastAPI Application Entrypoint & Middleware
│   │   └── seed.py                 # Initial Demo Database Seeder & Scenarios
│   ├── claritystock.db             # Local SQLite Database File
│   ├── Dockerfile                  # Container Blueprint for Backend
│   └── requirements.txt            # Python Dependencies Specification
├── frontend/                       # React 18 + TypeScript Web Application
│   ├── public/                     # Static Web Assets (Favicon, Icons)
│   ├── src/                        # Frontend Application Source Code
│   │   ├── components/             # Reusable Visual UI Components
│   │   │   ├── layout/             # Layout Shell & Navigation Components
│   │   │   │   └── AppShell.tsx    # Responsive Sidebar, Topbar, & Main Shell
│   │   │   ├── logistics/          # Supply Chain Tracking Visualizations
│   │   │   │   └── LocationTracker.tsx# Interactive Highway Map & Route Waypoints
│   │   │   └── ui/                 # Design System & Primitives
│   │   │       ├── DesignSystem.tsx# Cards, Buttons, Badges, Portal Modals
│   │   │       ├── FloatingCopilot.tsx# Docked Chat Drawer
│   │   │       ├── Logo.tsx        # ClarityStock AI Brand Logo SVG
│   │   │       └── OnboardingModal.tsx# 4-Step Interactive Welcome Tour
│   │   ├── lib/                    # Shared Utilities & Helpers
│   │   │   ├── api.ts              # Fetch Client with JWT Interceptor
│   │   │   └── auth.tsx            # React Context for User Authentication
│   │   ├── pages/                  # 19 Domain Pages (Single-Page App Routes)
│   │   │   ├── AgentWorkspacePage.tsx# Autonomous Agent Monitoring Console
│   │   │   ├── AICopilotPage.tsx   # Dedicated Full-Page Conversational Copilot
│   │   │   ├── AlertsPage.tsx      # System Notifications & Threshold Alerts
│   │   │   ├── AllocationPlannerPage.tsx# Tier-Aware Material Rebalancing Sandbox
│   │   │   ├── AmbiguityResolutionPage.tsx# Interactive NLP Ambiguity Workbench
│   │   │   ├── AnalyticsPage.tsx   # Historical Supply Chain Trends & Charts
│   │   │   ├── DeliveryRiskPage.tsx# Predictive Order Delay Dashboard (ORD-1005)
│   │   │   ├── EventMonitorPage.tsx# Real-Time Event & Webhook Stream
│   │   │   ├── InventoryPage.tsx   # Material Explorer & Stock Balances
│   │   │   ├── LoginPage.tsx       # Authentication & 1-Click Role Login
│   │   │   ├── MaterialDetailsPage.tsx# Single Material Deep-Dive & BOM View
│   │   │   ├── OrderDetailsPage.tsx# Order Inspector & CRD Extension Tool
│   │   │   ├── OrdersPage.tsx      # Customer Sales Orders Overview
│   │   │   ├── OverviewPage.tsx    # Executive KPI Dashboard & Stockout Alarms
│   │   │   ├── ProfilePage.tsx     # User Profile & Quick Role Switcher
│   │   │   ├── PurchaseOrderDetailsPage.tsx# Single PO Inspector & Tracking
│   │   │   ├── PurchaseOrdersPage.tsx# PO Proposals, Approvals & Goods Receipt
│   │   │   ├── RecommendationsPage.tsx# Actionable Solutions & Impact Simulation
│   │   │   ├── SettingsPage.tsx    # System Rules, Policies & API Settings
│   │   │   ├── SuppliersPage.tsx   # Supplier Directory & GPS Origin Setup
│   │   │   └── UserManagementPage.tsx# User Roles & Team Administration
│   │   ├── types/                  # TypeScript Data Models
│   │   │   └── index.ts            # Shared Interfaces & Type Definitions
│   │   ├── App.tsx                 # Main React Router Configuration
│   │   ├── index.css               # Tailwind CSS Imports & Keyframe Animations
│   │   └── main.tsx                # React DOM Mount Entrypoint
│   ├── package.json                # Frontend NPM Packages & Scripts
│   ├── tailwind.config.js          # Tailwind Color Palettes & Responsive Grid
│   └── vite.config.ts              # Vite Bundler & Proxy Configuration
├── notes/                          # Platform Documentation & Demo Dossiers
├── docker-compose.yml              # Multi-Container Orchestration Blueprint
├── LAUNCH_ALL.bat                  # 1-Click Windows Production Launcher
├── START_BACKEND.bat               # Windows Backend Startup Script
├── START_FRONTEND.bat              # Windows Frontend Startup Script
└── README.md                       # Project Landing Documentation
```

---

## 2. Detailed File-by-File Explanation

### Backend Core & API Layer

#### 1. `backend/app/main.py`
* **Purpose:** Entrypoint for the FastAPI application.
* **What it does:** Configures CORS middleware, registers all API routers, creates database tables on startup via `init_db()`, and exposes the root health-check endpoint (`/health`).
* **Input/Output:** Ingests incoming HTTP requests; returns JSON responses or routes them to sub-routers.
* **Dependencies:** `fastapi`, `app.core.config`, `app.core.database`, `app.api.*`.

#### 2. `backend/app/core/database.py`
* **Purpose:** Database engine configuration and session provider.
* **What it does:** Creates the SQLAlchemy SQLite engine with `check_same_thread=False` and WAL journal mode. Exposes the `get_db()` generator dependency injected into API routes.

#### 3. `backend/app/core/security.py`
* **Purpose:** Password encryption and JWT token handling.
* **What it does:** Hashes passwords with `bcrypt`, verifies login hashes, and encodes/decodes JSON Web Tokens with secret HMAC keys.

#### 4. `backend/app/models/models.py`
* **Purpose:** Central relational database definition.
* **What it contains:** Over 20 SQLAlchemy declarative models:
  * `User`, `Material`, `InventoryBalance`, `InventoryMovement`
  * `CustomerOrder`, `MaterialRequirement`, `Allocation`
  * `PurchaseOrder`, `PurchaseOrderItem`, `PurchaseProposal`
  * `Supplier`, `SupplierDelivery`, `Recommendation`, `AuditLog`, etc.
* **Used by:** Every backend service and API router.

#### 5. `backend/app/services/risk_service.py`
* **Purpose:** The predictive delay engine.
* **What it contains:**
  * `evaluate_order_risk()`: Multi-echelon critical path scheduler calculating schedule buffer ($\Delta_{\text{Buffer}} = \text{CRD} - \text{Projected Ship Date}$).
  * `_fit_delay_model()`: Trains Scikit-Learn `LogisticRegression` on historical supplier deliveries using chronological validation.
  * Calculates the **Latest Safe Procurement Date** countdown.

#### 6. `backend/app/services/allocation_service.py`
* **Purpose:** Material allocation and constraint satisfaction.
* **What it contains:**
  * `run_allocation()`: Deterministic multi-pass allocation engine supporting Policy A (CRD-first) and Policy B (VIP Tier-first).
  * `run_milp_optimized_allocation()`: SciPy Mixed-Integer Linear Programming solver.
  * Supports `simulate=True` for non-mutating preview.

#### 7. `backend/app/services/problem_solving_service.py`
* **Purpose:** Prescriptive recommendation engine.
* **What it contains:** Detects inventory bottlenecks, calculates exact PO purchase quantities, runs non-mutating what-if impact simulations, and blocks fake problem resolutions until stock arrives.

#### 8. `backend/app/services/tracking_service.py`
* **Purpose:** Geospatial GPS tracking of inbound raw material shipments.
* **What it contains:** Indian industrial hub geocoding, Great-Circle Haversine calculations, highway route waypoints (e.g., NH48), and real-time truck coordinate interpolation.

#### 9. `backend/app/services/ambiguity_service.py`
* **Purpose:** Natural language ambiguity identification.
* **What it contains:** AST token classifier detecting 7 ambiguity vectors (Referential, Lexical, Scope, etc.) and generating clarification chips.

---

### Frontend Core & UI Layer

#### 1. `frontend/src/App.tsx`
* **Purpose:** Main client-side router and theme provider.
* **What it contains:** React Router configuration defining all 19 application routes wrapped inside `AppShell` and `AuthProvider`.

#### 2. `frontend/src/components/layout/AppShell.tsx`
* **Purpose:** Primary application frame.
* **What it contains:** Sidebar navigation with route badges, top header with 1-click role switcher, theme toggle (light/dark), and embedded `FloatingCopilot`.

#### 3. `frontend/src/components/ui/DesignSystem.tsx`
* **Purpose:** Reusable atomic UI library.
* **What it contains:**
  * `Card`, `Button`, `StatusBadge`, `PageHeader`, `LoadingState`
  * `ConfirmModal`: Rendered using `createPortal(..., document.body)` with `z-[9999]` for clipping-free popup presentation.

#### 4. `frontend/src/components/logistics/LocationTracker.tsx`
* **Purpose:** Interactive logistics and GPS visualizer.
* **What it contains:** Clean SVG canvas map rendering truck positions, highway waypoints, transit progress bar, and speed telemetry.

#### 5. `frontend/src/pages/DeliveryRiskPage.tsx`
* **Purpose:** The predictive order delivery dashboard.
* **What it does:** Displays orders classified by risk (`CRITICAL`, `HIGH RISK`, `ON TRACK`), schedule buffer days, shortage materials, and direct links to simulate solutions.

#### 6. `frontend/src/pages/RecommendationsPage.tsx`
* **Purpose:** The prescriptive action center ("Solve Delivery Problems").
* **What it does:** Displays diagnostic cards, side-by-side What-If impact simulation tables, and PO proposal triggers.

#### 7. `frontend/src/pages/AllocationPlannerPage.tsx`
* **Purpose:** Interactive material rebalancing sandbox.
* **What it does:** Lets planners toggle between CRD-first and VIP Customer Tier priority, running live simulations before committing to the warehouse floor.
