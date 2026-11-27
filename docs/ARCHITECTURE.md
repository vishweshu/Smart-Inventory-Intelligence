# STOCKPILOT AI — System Architecture

## 1. Layered Separation of Concerns

STOCKPILOT AI strictly separates deterministic mathematical engines from AI reasoning and API controllers:

- **`app/engines/` (Deterministic Core)**:
  - `inventory_engine.py`: Computes `NET AVAILABILITY = ON-HAND + CONFIRMED INCOMING - ALLOCATED`, separates physical stock from future shipments, ignores cancelled shipments, prevents negative stock, and calculates moving-average daily demand + stock-out dates.
  - `allocation_engine.py`: Allocates stock deterministically by `Earliest CRD -> Earliest Order Date -> Order ID`, respects locked reservations, and provides a non-destructive allocation simulator.
  - `order_risk_engine.py`: Computes `material_readiness_date`, `expected_completion_date`, `projected_ship_date`, `predicted_delay_days`, `risk_score (0-100)`, and grounded root-cause explanations.
  - `supplier_engine.py`: Ranks alternative suppliers using persisted cost, lead-time, and reliability metrics.
  - `procurement_engine.py`: Computes `Suggested Purchase Qty = Required Material Qty + Safety Stock Target - Projected Available Inventory`, applies MOQs and deduplication, and enforces the human-only Purchase Order approval gate.
  - `alert_engine.py`: Generates early-warning alerts and separates stale-feed telemetry alerts from genuine stock shortages.
  - `simulation_engine.py`: Runs sandboxed What-If simulations in memory without modifying live database records.

- **`app/streaming/` (Event Pipeline)**:
  - Abstract `EventBus` interface with `RedisStreamsEventBus` (`XADD`/`XREVRANGE`), `InProcessEventBus` (local demo fallback), and `KafkaEventBus` (drop-in extension point).
  - `processor.py` enforces idempotency (`ProcessedEvent`), validation, Dead Letter Queue isolation (`DeadLetterEvent`), event replay, and WebSocket live broadcasts.

- **`app/agents/` (Multi-Agent Intelligence)**:
  - 6 specialized agents (`InventoryWatcher`, `OrderRiskAnalyst`, `ProcurementIntelligenceAgent`, `SupplierMonitor`, `OperationsCopilot`, `DataQualityGuardian`).
  - Interchangeable `LLMProvider` (`DeterministicGroundedProvider`, `OllamaProvider`, `OpenAICompatibleProvider`).
  - Tool registry (`AGENT_TOOL_PERMISSIONS`) grants **READ and RECOMMEND permissions only** — AI can never create a PO or send supplier emails.

- **`app/security/` (RBAC & Audit)**:
  - PBKDF2-HMAC-SHA256 password hashing, JWT authentication, backend role enforcement (`ADMINISTRATOR`, `INVENTORY_PLANNER`, `PROCUREMENT_MANAGER`, `OPERATIONS_MANAGER`), and immutable `audit_logs`.
