# Project Architecture & Workflow Diagrams
## Smart Inventory Intelligence (ClarityStock AI)

> **Visual Modeling:** Rendered with standard GitHub Flavored Mermaid notation.  
> **Diagrams Included:** System Architecture, Order Lifecycle, AI/ML Delay Engine, and Database ER.

---

## 1. Overall System Architecture Diagram

```mermaid
flowchart TD
    subgraph Client["Frontend Client (React 18 + Vite)"]
        UI["Tailwind CSS 19-Page Dashboard"]
        Query["TanStack React Query (State/Cache)"]
        Router["React Router DOM (Client Routing)"]
        Portal["React Portals (z-[9999] Modals)"]
    end

    subgraph API["Backend Web API (FastAPI + Python 3.11)"]
        FastAPI["Uvicorn ASGI Server (:18421)"]
        Auth["JWT & RBAC Security Middleware"]
        Pydantic["Pydantic v2 Request Validation"]
    end

    subgraph Intelligence["Intelligence & Optimization Engine"]
        ML["Scikit-Learn Logistic Regression (Delay Risk)"]
        MILP["SciPy Linear Programming (Allocations)"]
        AST["NLP AST Parser (Ambiguity Engine)"]
        GPS["Haversine Highway Corridors (Tracking)"]
        Sim["In-Memory Non-Mutating Sandbox"]
    end

    subgraph Data["Relational Database Storage"]
        SQLite[("SQLite 3 (WAL Journal Mode)")]
        SQLAlchemy["SQLAlchemy 2.0 ORM"]
    end

    UI --> Query
    Query --> Router
    Router --> Portal
    Query -->|REST JSON + Bearer JWT| FastAPI
    FastAPI --> Auth
    Auth --> Pydantic
    Pydantic --> Intelligence
    Intelligence --> SQLAlchemy
    SQLAlchemy --> SQLite
```

---

## 2. Complete Order Lifecycle & Problem Resolution Workflow

```mermaid
sequenceDiagram
    autonumber
    actor Planner as Inventory Planner
    participant Frontend as ClarityStock UI
    participant API as FastAPI Backend
    participant Engine as Critical Path Risk Engine
    participant DB as SQLite Database

    Planner->>Frontend: Opens Delivery Risk Dashboard
    Frontend->>API: GET /api/delivery-risk
    API->>Engine: evaluate_order_risk(ORD-1005)
    Engine->>DB: Query Requirements, Inventory & Inbound POs
    DB-->>Engine: Returns 30-unit Shortage on RM-102
    Engine-->>API: Projected Buffer = -4 days (CRITICAL)
    API-->>Frontend: Display Alert Card with Simulation Shortcut

    Planner->>Frontend: Clicks "Simulate Impact"
    Frontend->>API: POST /api/problems/1/simulate (simulate=true)
    API->>Engine: Run In-Memory Sandbox (Zero DB writes)
    Engine-->>Frontend: Returns Side-by-Side Comparison Table

    Planner->>Frontend: Clicks "Create PO Proposal" (Exact 30 units)
    Frontend->>API: POST /api/proposals
    API->>DB: Insert PurchaseProposal (PENDING_APPROVAL)
    
    actor Manager as Procurement Manager
    Manager->>Frontend: Approves Proposal
    Frontend->>API: POST /api/proposals/1/approve
    API->>DB: Convert to Confirmed PO; Incoming Stock +30

    actor Warehouse as Warehouse Operator
    Warehouse->>Frontend: Clicks "Receive Goods"
    Frontend->>API: POST /api/purchase-orders/1/receive
    API->>DB: On-Hand +30, Incoming -30, Allocate to ORD-1005
    API->>Engine: Re-evaluate ORD-1005
    Engine-->>Frontend: Buffer = +2 days ahead (ON TRACK)
```

---

## 3. Machine Learning Delay Prediction Architecture

```mermaid
flowchart LR
    subgraph DataCollection["1. Historical Ingestion"]
        A["Past Supplier Deliveries (100+ events)"]
        B["Standard Lead Time (Days)"]
        C["Order Quantity Ratio"]
        D["Seasonal Month Sin/Cos"]
    end

    subgraph ModelPipeline["2. Chronological ML Pipeline"]
        E["Chronological 75/25 Train-Test Split"]
        F["Scikit-Learn Logistic Regression (L2)"]
        G["ROC-AUC & F1 Holdout Evaluation"]
    end

    subgraph RealTimeInference["3. Real-Time Production"]
        H["Active Inbound PO"]
        I["Live Delay Probability (0.0 - 1.0)"]
        J["Critical Path Buffer Recalculation"]
    end

    A --> E
    B --> E
    C --> E
    D --> E
    E --> F
    F --> G
    G --> H
    H --> I
    I --> J
```

---

## 4. Ambiguity Resolution & NLP Parser Workflow

```mermaid
stateDiagram-v2
    [*] --> InputReceived: User submits natural language prompt
    InputReceived --> TokenAnalysis: AST Dependency Token Parser
    
    state TokenAnalysis {
        [*] --> CheckPronouns: Detect bare demonstratives (it, this, that)
        CheckPronouns --> CheckVagueTerms: Detect subjective words (fast, urgent)
        CheckVagueTerms --> CheckScope: Detect unbounded sets (low stock, all)
    }

    TokenAnalysis --> ScoreCalculation: Uncertainty Score (0 to 100)
    
    state Decision <<choice>>
    ScoreCalculation --> Decision
    
    Decision --> SafeExecution: Score <= 25 (Crystal Clear)
    Decision --> InterceptAndClarify: Score > 25 (Ambiguous)
    
    SafeExecution --> GroundedSQLQuery: Execute schema-constrained tool
    InterceptAndClarify --> RenderChips: Display clickable clarification chips
    RenderChips --> InputReceived: User selects unambiguous chip
    GroundedSQLQuery --> [*]: Output verified JSON answer
```
