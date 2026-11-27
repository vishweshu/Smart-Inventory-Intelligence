export type UserRole =
  | "INVENTORY_PLANNER"
  | "PROCUREMENT_MANAGER"
  | "OPERATIONS_MANAGER"
  | "ADMIN";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role_name: UserRole;
  role_display: string;
  department: string;
  is_active: boolean;
  is_demo: boolean;
  onboarding_completed: boolean;
  last_login_at?: string | null;
}

export interface DemoAccount {
  email: string;
  full_name: string;
  role_name: UserRole;
  role_display: string;
  description: string;
  demo_password: string;
}

export interface MaterialItem {
  id: number;
  material_code: string;
  name: string;
  category: string;
  unit: string;
  unit_cost: number;
  on_hand_qty: number;
  confirmed_incoming_qty: number;
  unconfirmed_po_qty: number;
  allocated_qty: number;
  net_availability: number;
  safety_stock: number;
  reorder_point: number;
  lead_time_days: number;
  status: "Healthy" | "Low Stock" | "Critical" | "Out of Stock";
  formula_breakdown: string;
  supplier_id: number;
  supplier_name: string;
  supplier_code: string;
  projected_shortage_qty: number;
  total_active_demand_qty: number;
  description?: string;
  is_demo: boolean;
  last_updated_at: string;
}

export interface CustomerOrderItem {
  id: number;
  order_code: string;
  customer_name: string;
  customer_tier: string;
  priority_label: string;
  priority_rank: number;
  order_created_at: string;
  crd_date: string;
  projected_ship_date?: string | null;
  status: string;
  allocation_status: string;
  risk_level: "ON TRACK" | "LOW RISK" | "MEDIUM RISK" | "HIGH RISK" | "CRITICAL";
  risk_probability?: number | null;
  risk_explanation?: string | null;
  is_demo: boolean;
  requirements: Array<{
    material_code: string;
    material_name: string;
    unit: string;
    required_qty: number;
    allocated_qty: number;
    shortage_qty: number;
  }>;
}

export interface AmbiguityAnalysis {
  id?: number | null;
  original_input: string;
  detected_ambiguity: boolean;
  ambiguity_category: string;
  unclear_phrase?: string | null;
  possible_interpretations: string[];
  confidence_score: number;
  uncertainty_score: number;
  uncertainty_band: "LOW" | "MODERATE" | "HIGH";
  decision_behavior: string;
  context_used: Record<string, unknown>;
  clarification_question?: string | null;
  resolution_status: string;
  resolved_instruction?: string;
  analysis_mode: string;
}
