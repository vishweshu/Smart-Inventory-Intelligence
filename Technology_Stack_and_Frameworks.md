# Technology Stack & Frameworks Specification
## Smart Inventory Intelligence (ClarityStock AI)

> **Document Status:** Verified against project source code and configuration files.  
> **Written In:** Simple, accessible English with technical accuracy.

---

## 1. Overview of Technologies

Smart Inventory Intelligence is built using a modern full-stack architecture that splits cleanly into:
1. A **Frontend Web Application** (React, TypeScript, Tailwind CSS, Vite)
2. A **Backend API Server** (Python 3.10+, FastAPI, SQLAlchemy, SQLite, Scikit-Learn, SciPy)
3. **Hardware / Telemetry Integration** (Great-Circle GPS Highway Tracking)

---

## 2. Programming Languages

### 1. Python (Version 3.10 / 3.11)
* **What it is:** A high-level, readable programming language widely used for web backends and data science.
* **Where it is used:** Powers the entire `backend/` directory (`app/main.py`, `app/services/*`, `app/api/*`, `app/models/*`).
* **Why it is used:** Python has the best ecosystem for combining mathematical optimization (`scipy`), machine learning (`scikit-learn`), and high-speed web APIs (`fastapi`).
* **How it communicates:** Runs the FastAPI web server, connects to SQLite via SQLAlchemy ORM, and serves JSON REST endpoints to the frontend.

### 2. TypeScript (Version 5.5+)
* **What it is:** JavaScript with strict type safety and compile-time error checking.
* **Where it is used:** Powers the entire `frontend/` directory (`src/App.tsx`, `src/pages/*`, `src/components/*`, `src/lib/*`).
* **Why it is used:** Prevents common runtime bugs (such as passing a `null` customer order or accessing missing inventory fields) before code ever runs in the browser.
* **How it communicates:** Transpiled to standard JavaScript by Vite to run in any modern web browser.

### 3. HTML5 & CSS3
* **What it is:** The foundational markup and styling languages of the web.
* **Where it is used:** `frontend/index.html` and `frontend/src/index.css`.
* **Why it is used:** Defines the visual layout, typography, responsive grid, animations, and dark mode theming.

---

## 3. Frontend Frameworks & Libraries

### 1. React (Version 18.3.1)
* **What it is:** The industry-standard component-based user interface library created by Meta.
* **Where it is used:** Every single page and UI component in `frontend/src/`.
* **Why it is used:** Enables reactive user interfaces. When an order status changes or a delivery truck moves, only the affected UI components re-render without reloading the entire page.
* **Key Feature Used:** `React Portals` (`createPortal(..., document.body)`) to render popups, modals, and simulation drawers at the root DOM level (`z-[9999]`), preventing them from being clipped by page CSS animations.

### 2. Vite (Version 5.4+)
* **What it is:** Next-generation frontend build tool and local development server.
* **Where it is used:** `frontend/vite.config.ts`, `frontend/package.json`.
* **Why it is used:** Starts up in milliseconds and provides instant Hot Module Replacement (HMR) during coding.

### 3. Tailwind CSS (Version 3.4+)
* **What it is:** A utility-first CSS framework.
* **Where it is used:** `frontend/tailwind.config.js`, `frontend/src/index.css`, and styling classes across all components.
* **Why it is used:** Eliminates large messy stylesheet files by styling elements directly with clean utility classes (e.g., `flex`, `p-4`, `bg-slate-900`, `rounded-xl`). Supports dark mode effortlessly.

### 4. TanStack React Query (Version 5.x)
* **What it is:** Advanced server-state management and caching library for React.
* **Where it is used:** In pages like `AllocationPlannerPage.tsx`, `DeliveryRiskPage.tsx`, and `PurchaseOrdersPage.tsx`.
* **Why it is used:** Automatically handles loading spinners, background refetching, error states, and cache invalidation when data updates.

### 5. React Router DOM (Version 6.26+)
* **What it is:** Client-side routing library for single-page web applications.
* **Where it is used:** `frontend/src/App.tsx`.
* **Why it is used:** Enables instant page navigation between all 19 application routes without any full-page browser reloads.

### 6. Lucide React (Version 0.441+)
* **What it is:** A clean, modern icon library.
* **Where it is used:** Icons across all buttons, cards, status badges, and navigation menus.

---

## 4. Backend Frameworks & Libraries

### 1. FastAPI (Version 0.111+)
* **What it is:** A modern, high-performance web framework for building REST APIs with Python based on standard Python type hints.
* **Where it is used:** `backend/app/main.py` and all routers under `backend/app/api/`.
* **Why it is used:** Automatic OpenAPI / Swagger interactive documentation, high asynchronous speed, and automatic request data validation.

### 2. Uvicorn (Version 0.30+)
* **What it is:** Lightning-fast ASGI (Asynchronous Server Gateway Interface) web server implementation for Python.
* **Where it is used:** Server runtime starting `app.main:app` on port 18421.

### 3. Pydantic (Version 2.x)
* **What it is:** Data validation and settings management library using Python type annotations.
* **Where it is used:** `backend/app/schemas/schemas.py`.
* **Why it is used:** Validates incoming JSON bodies (e.g., order quantities, dates, supplier IDs). If data is malformed, it immediately returns a friendly 422 error.

### 4. SQLAlchemy (Version 2.0+)
* **What it is:** The premier Python SQL toolkit and Object-Relational Mapper (ORM).
* **Where it is used:** `backend/app/core/database.py`, `backend/app/models/models.py`, and across all services.
* **Why it is used:** Translates Python classes and queries into SQL queries without writing raw SQL strings, protecting against SQL injection attacks.

---

## 5. Database Technology

### SQLite 3 (with WAL Mode)
* **What it is:** A self-contained, serverless, zero-configuration SQL relational database engine.
* **Database File:** `backend/claritystock.db`.
* **Configuration:** 
  * `PRAGMA foreign_keys = ON` (Enforces referential integrity between orders, materials, and suppliers).
  * `PRAGMA journal_mode = WAL` (Write-Ahead Logging enables high-concurrency reading while writing).
* **Why it is used:** Zero setup friction, perfect reliability, local persistence, and instant portability.

---

## 6. AI, Machine Learning & Mathematical Algorithms

### 1. Scikit-Learn (`sklearn.linear_model.LogisticRegression`)
* **Where it is used:** `backend/app/services/risk_service.py`.
* **Purpose:** Predicts supplier delivery delay probability ($0.0$ to $1.0$).
* **Features Trained On:**
  1. Standard supplier lead time in days.
  2. Order quantity ratio ($\min(5.0, \text{qty} / 100)$).
  3. Historical supplier delay rate ($\% \text{ of orders late}$).
  4. Historical average delay in days.
  5. Standard deviation of past delays ($\sigma$).
  6. Cyclical seasonal month feature ($\sin(2\pi \cdot \text{month} / 12)$).
* **Validation:** Chronological holdout validation (75% train / 25% test) so future deliveries never leak into past training data.

### 2. SciPy (`scipy.optimize.milp`)
* **Where it is used:** `backend/app/services/allocation_service.py`.
* **Purpose:** Mixed-Integer Linear Programming (MILP) for optimal material allocation.
* **Why it is used:** Guarantees mathematically optimal order fulfillment when materials are scarce, maximizing priority tier fulfillment while penalizing partial completion.

### 3. Abstract Syntax Tree (AST) & Spacy NLP Token Parser
* **Where it is used:** `backend/app/services/ambiguity_service.py`.
* **Purpose:** Natural language ambiguity identification and resolution.
* **Why it is used:** Scans user text for 7 ambiguity types (Referential, Lexical, Scope, Temporal, Numerical, Conditional, Structural) and calculates an Uncertainty Score (0–100) before allowing database operations.

### 4. Geospatial Haversine Telemetry Engine
* **Where it is used:** `backend/app/services/tracking_service.py`.
* **Purpose:** Calculates great-circle distance between Indian industrial manufacturing hubs (Jamshedpur, Pune, Chennai, Dahej/Gujarat) and the factory dock in Peenya, Bengaluru, interpolating highway truck waypoints in real time.

---

## 7. Authentication & Security

* **JWT (JSON Web Tokens):** Uses `python-jose` to sign bearer tokens with user ID, email, and role.
* **Password Hashing:** Uses `passlib` with `bcrypt` salt algorithms. Plaintext passwords are never stored.
* **Role-Based Access Control (RBAC):** Strict permissions enforced across 4 roles: `INVENTORY_PLANNER`, `PROCUREMENT_SPECIALIST`, `WAREHOUSE_OPERATOR`, and `EXECUTIVE_VIEWER`.

---

## 8. Summary Technology Matrix

| Category | Technology | Version | Purpose in Project |
| :--- | :--- | :--- | :--- |
| **Language** | Python | 3.10+ | Backend API, ML services, and optimization |
| **Language** | TypeScript | 5.5+ | Frontend application and type safety |
| **Frontend Framework**| React | 18.3.1 | Reactive user interface components |
| **Styling** | Tailwind CSS | 3.4.1 | Utility-first responsive design system |
| **Icons** | Lucide React | 0.441+ | Visual icons across the web dashboard |
| **State/Query** | TanStack React Query| 5.x | Server-state caching and async management |
| **Routing** | React Router DOM | 6.26+ | Client-side 19-route SPA navigation |
| **Backend Framework** | FastAPI | 0.111+ | Asynchronous REST API routing |
| **Web Server** | Uvicorn | 0.30+ | ASGI web server for Python |
| **ORM** | SQLAlchemy | 2.0+ | Relational object mapping and transactions |
| **Database** | SQLite 3 | Embedded | Local database with WAL concurrency mode |
| **Machine Learning** | Scikit-Learn | 1.4+ | Logistic regression delay classifier |
| **Optimization** | SciPy | 1.13+ | Mixed-Integer Linear Programming allocation |
| **Data Science** | NumPy | 1.26+ | Fast mathematical vector and trigonometric ops |
| **Authentication** | Passlib / Python-Jose| Latest | Bcrypt password hashing and JWT authorization |
