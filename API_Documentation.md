# REST API Reference Documentation
## Smart Inventory Intelligence (ClarityStock AI)

> **API Base URL:** `http://127.0.0.1:18421`  
> **Interactive Swagger UI:** `http://127.0.0.1:18421/docs`  
> **OpenAPI Schema:** `http://127.0.0.1:18421/openapi.json`  
> **Security:** Bearer JWT Token in `Authorization: Bearer <token>` header

---

## 1. Authentication Endpoints (`/api/auth`)

### `POST /api/auth/token`
* **Purpose:** Log in and receive an access token.
* **Request Body:** Form data with `username` (email) and `password`.
* **Response:**
  ```json
  {
    "access_token": "eyJhbGciOiJIUzI1NiIsIn...",
    "token_type": "bearer",
    "user": {
      "id": 1,
      "email": "planner@claritystock.ai",
      "role_name": "INVENTORY_PLANNER"
    }
  }
  ```

### `GET /api/auth/me`
* **Purpose:** Fetch current authenticated user's profile and active permissions.

---

## 2. Inventory & Materials (`/api/materials`)

### `GET /api/materials`
* **Purpose:** Returns all materials with their live on-hand, incoming, allocated, and net available balances.
* **Query Parameters:** `category`, `search`, `low_stock_only` (boolean).

### `POST /api/materials`
* **Purpose:** Create a new raw material SKU.
* **Request Body:**
  ```json
  {
    "material_code": "RM-305",
    "name": "Precision Titanium Bolt M8",
    "category": "Fasteners",
    "unit": "pcs",
    "safety_stock_qty": 100,
    "unit_cost": 4.50,
    "lead_time_days": 5,
    "initial_on_hand": 250
  }
  ```

---

## 3. Customer Orders & Risk (`/api/orders`, `/api/delivery-risk`)

### `GET /api/orders`
* **Purpose:** List all customer sales orders with status, tier, CRD date, and line requirements.

### `GET /api/delivery-risk`
* **Purpose:** Returns orders evaluated by the multi-echelon critical path engine.
* **Response Payload:**
  ```json
  {
    "orders": [
      {
        "order_id": 5,
        "order_code": "ORD-1005",
        "customer_name": "Meridian Automation",
        "crd_date": "2026-12-04",
        "projected_ship_date": "2026-12-08",
        "days_early_or_late": -4,
        "risk_level": "CRITICAL",
        "shortage_materials": [
          {
            "material_code": "RM-102",
            "material_name": "Aerospace Aluminum Plate",
            "shortage_qty": 30.0,
            "unit": "pcs",
            "lead_time_days": 7
          }
        ],
        "latest_safe_procurement_date": "2026-11-24",
        "procurement_deadline_countdown_days": -4
      }
    ]
  }
  ```

### `POST /api/orders/{id}/extend-crd`
* **Purpose:** Negotiate a delivery extension with the customer and log the audit change.
* **Request Body:** `{ "new_crd_date": "2026-12-14", "reason": "Customer agreed to 10-day buffer" }`

---

## 4. Allocation Planning & Optimization (`/api/allocations`)

### `GET /api/allocations/current`
* **Purpose:** Fetch active committed material allocations for every open order requirement.

### `POST /api/allocations/run`
* **Purpose:** Run deterministic or priority-weighted allocation.
* **Request Body:**
  ```json
  {
    "simulate": true,
    "policy": {
      "sort_keys": ["priority_rank", "crd_date", "order_created_at"],
      "version": "sim-priority-first"
    }
  }
  ```
* **Behavior:**
  * When `simulate == true`: Computes rebalanced quantities in memory with zero DB writes. Returns before/after comparison vectors.
  * When `simulate == false`: Commits new allocations atomically and updates `inventory_balances.allocated_qty`.

---

## 5. Problem Solving & Prescriptions (`/api/problems`)

### `GET /api/problems`
* **Purpose:** Returns active prescriptive recommendations (e.g., `REC-1001` for `ORD-1005`).

### `POST /api/problems/{id}/simulate`
* **Purpose:** Run a non-mutating impact simulation for a specific recommendation.
* **Response:** Side-by-side metrics across 4 scenarios: *No Action*, *Primary Supplier*, *Expedited Vendor*, and *Extend CRD*.

### `POST /api/problems/{id}/resolve`
* **Purpose:** Mark a delivery bottleneck as resolved.
* **Safety Invariant:** If raw materials are still physically missing or in transit, rejects with HTTP 400: *"Cannot resolve: materials have not arrived at warehouse yet."* Supports manager override with documented reason.

---

## 6. Live Highway GPS Tracking (`/api/tracking`)

### `GET /api/tracking/{po_id}`
* **Purpose:** Returns real-time GPS telemetry for an inbound purchase order truck.
* **Response Payload:**
  ```json
  {
    "po_number": "PO-2026-089",
    "origin_city": "India (Pune)",
    "origin_coords": [18.5204, 73.8567],
    "destination": "Peenya Factory, Bengaluru",
    "destination_coords": [13.0285, 77.5195],
    "corridor": "NH48 (Golden Quadrilateral Corridor)",
    "current_coords": [15.421, 75.124],
    "current_speed_kmh": 62.5,
    "transit_progress_pct": 58.4,
    "distance_remaining_km": 352,
    "status": "IN_TRANSIT"
  }
  ```

---

## 7. Natural Language Copilot & Ambiguity (`/api/copilot`, `/api/ambiguity`)

### `POST /api/ambiguity/analyze`
* **Purpose:** Inspect user prompt syntax for ambiguity vectors.
* **Request Body:** `{ "prompt": "Reorder low stock fast" }`
* **Response:**
  ```json
  {
    "uncertainty_score": 65,
    "detected_ambiguities": [
      { "type": "SCOPE", "token": "low stock", "explanation": "Unbounded material threshold" },
      { "type": "LEXICAL", "token": "fast", "explanation": "Non-quantifiable transit speed" }
    ],
    "clarification_chips": [
      { "label": "Reorder All Below Safety Stock (Standard 7d)", "resolved_prompt": "Reorder all materials below safety stock with standard lead time" },
      { "label": "Reorder Critical RM-102 (Air Expedited 2d)", "resolved_prompt": "Create expedited PO for 30 units of RM-102 via Air Freight" }
    ]
  }
  ```
