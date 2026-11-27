export type UserRole =
  | "ADMINISTRATOR"
  | "INVENTORY_PLANNER"
  | "PROCUREMENT_MANAGER"
  | "OPERATIONS_MANAGER";

export interface AuthUser {
  id: number;
  username: string;
  full_name: string;
  email: string;
  role: UserRole;
  permissions: string[];
}

export interface MaterialSnapshot {
  id: number;
  material_code: string;
  name: string;
  sku: string;
  category: string;
  description: string;
  unit: string;
  warehouse_id: number;
  warehouse_name: string;
  supplier_id: number;
  supplier_name: string;
  on_hand_qty: number;
  allocated_qty: number;
  physical_available_qty: number;
  confirmed_incoming_qty: number;
  net_availability_qty: number;
  safety_stock: number;
  reorder_point: number;
  calculated_reorder_point: number;
  min_order_qty: number;
  lead_time_days: number;
  unit_cost: number;
  inventory_value: number;
  avg_daily_demand: number;
  demand_std_dev: number;
  days_of_inventory_remaining: number;
  days_with_incoming: number;
  projected_stock_out_date: string | null;
  stock_status: "HEALTHY" | "LOW" | "CRITICAL" | "OUT_OF_STOCK";
  is_feed_stale: boolean;
  feed_age_minutes: number;
  freshness_threshold_minutes: number;
  last_feed_at: string | null;
  updated_at: string | null;
  incoming_shipments: Array<{
    shipment_number: string;
    quantity: number;
    status: string;
    expected_arrival_date: string;
    delay_days: number;
  }>;
  transactions?: Array<{
    id: number;
    tx_type: string;
    quantity: number;
    balance_after: number;
    reference_type: string;
    reference_id: string;
    notes: string;
    created_by: string;
    created_at: string;
  }>;
}

export interface CustomerOrderItem {
  id: number;
  order_number: string;
  customer_id: number;
  customer_name: string;
  customer_city: string;
  status: string;
  priority_rank: number;
  order_date: string;
  crd: string;
  days_remaining: number;
  production_lead_time_days: number;
  material_readiness_date: string | null;
  expected_completion_date: string | null;
  projected_ship_date: string | null;
  predicted_delay_days: number;
  risk_score: number;
  risk_level: "GREEN" | "YELLOW" | "ORANGE" | "RED";
  risk_explanation: string;
  recommended_action: string;
  allocation_status: string;
  total_value: number;
  is_locked: boolean;
  items: Array<{
    product_id: number;
    product_code: string;
    product_name: string;
    quantity: number;
    unit_price: number;
  }>;
  requirements: Array<{
    material_id: number;
    material_code: string;
    material_name: string;
    unit: string;
    required_qty: number;
    allocated_qty: number;
    shortage_qty: number;
  }>;
}
