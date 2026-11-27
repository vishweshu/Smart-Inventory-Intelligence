import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Boxes,
  CheckCircle2,
  ClipboardCheck,
  FlaskConical,
  ShoppingCart,
  Sparkles,
} from "lucide-react";
import { Link } from "react-router-dom";
import {
  ConsumptionTrendChart,
  InventoryHealthChart,
  OrderRiskBarChart,
} from "../charts/DashboardCharts";
import { ErrorState, LoadingState, StatusBadge } from "../components/ui";
import { apiRequest, formatDateShort, formatINR } from "../services/api";
import { CustomerOrderItem } from "../types";

export const CommandCenterPage: React.FC = () => {
  const [chartTab, setChartTab] = useState<"orders" | "stock" | "trend">("orders");

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: () => apiRequest<any>("/dashboard/summary"),
    refetchInterval: 10000,
  });

  const { data: orders } = useQuery({
    queryKey: ["orders"],
    queryFn: () => apiRequest<CustomerOrderItem[]>("/orders"),
  });

  if (isLoading) return <LoadingState label="Loading overview..." />;
  if (error) return <ErrorState message={(error as Error).message} onRetry={() => refetch()} />;

  const k = data.kpis;
  const urgentOrders = (orders || [])
    .filter((o) => o.risk_level === "RED" || o.risk_level === "ORANGE")
    .slice(0, 4);

  return (
    <div className="space-y-8">
      {/* Simple Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">Factory Overview</h1>
          <p className="text-sm text-slate-400 mt-1">
            {k.predicted_late_deliveries} orders may miss their due date, {k.critical_stock_items} materials are low, and {k.pending_purchase_approvals} restock drafts need approval.
          </p>
        </div>
        <Link
          to="/agents"
          className="self-start sm:self-auto px-4 py-2.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-xs font-semibold text-white inline-flex items-center gap-2 transition"
        >
          <Sparkles className="h-4 w-4" /> Ask AI Assistant
        </Link>
      </div>

      {/* 3 Clean Primary Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        <Link to="/orders" className="panel p-6 hover:border-red-500/40 transition flex flex-col justify-between gap-4">
          <div className="flex items-center justify-between text-slate-300">
            <span className="text-sm font-medium">Late Customer Orders</span>
            <ClipboardCheck className="h-5 w-5 text-red-400" />
          </div>
          <div>
            <div className="text-4xl font-bold font-mono text-red-400">
              {k.predicted_late_deliveries}
              <span className="text-sm font-normal text-slate-400 ml-2">of {k.open_customer_orders} orders</span>
            </div>
            <p className="text-xs text-slate-400 mt-2">
              {data.crd_performance.on_time_rate_pct}% on-time delivery rate
            </p>
          </div>
          <span className="text-xs font-medium text-red-300 inline-flex items-center gap-1">
            Inspect orders <ArrowRight className="h-3.5 w-3.5" />
          </span>
        </Link>

        <Link to="/inventory" className="panel p-6 hover:border-amber-500/40 transition flex flex-col justify-between gap-4">
          <div className="flex items-center justify-between text-slate-300">
            <span className="text-sm font-medium">Low Warehouse Stock</span>
            <Boxes className="h-5 w-5 text-amber-400" />
          </div>
          <div>
            <div className="text-4xl font-bold font-mono text-amber-400">
              {k.critical_stock_items}
              <span className="text-sm font-normal text-slate-400 ml-2">of {k.total_skus} materials</span>
            </div>
            <p className="text-xs text-slate-400 mt-2">
              Stock value: {formatINR(k.total_inventory_value_inr)}
            </p>
          </div>
          <span className="text-xs font-medium text-amber-300 inline-flex items-center gap-1">
            Check warehouse <ArrowRight className="h-3.5 w-3.5" />
          </span>
        </Link>

        <Link to="/procurement" className="panel p-6 hover:border-cyan-500/40 transition flex flex-col justify-between gap-4">
          <div className="flex items-center justify-between text-slate-300">
            <span className="text-sm font-medium">Restocks to Approve</span>
            <ShoppingCart className="h-5 w-5 text-cyan-400" />
          </div>
          <div>
            <div className="text-4xl font-bold font-mono text-cyan-400">
              {k.pending_purchase_approvals}
              <span className="text-sm font-normal text-slate-400 ml-2">waiting sign-off</span>
            </div>
            <p className="text-xs text-slate-400 mt-2">
              +{k.incoming_inventory_units.toLocaleString()} units currently in transit
            </p>
          </div>
          <span className="text-xs font-medium text-cyan-300 inline-flex items-center gap-1">
            Review &amp; approve <ArrowRight className="h-3.5 w-3.5" />
          </span>
        </Link>
      </div>

      {/* Focused 2-Column Workspace: Priority Issues + Single Switchable Chart */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="panel p-6 lg:col-span-7 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-white">Needs Attention Today</h2>
            <Link to="/orders" className="text-xs text-blue-400 hover:underline">
              All orders →
            </Link>
          </div>

          {urgentOrders.length === 0 ? (
            <div className="p-6 rounded-lg bg-[#090E1B] border border-[#1B253B] text-sm text-emerald-400 flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4" /> Everything is on schedule!
            </div>
          ) : (
            <div className="divide-y divide-[#1B253B]">
              {urgentOrders.map((o) => {
                const shortages = o.requirements.filter((r) => r.shortage_qty > 0);
                return (
                  <Link
                    key={o.id}
                    to="/orders"
                    className="py-3.5 first:pt-1 last:pb-1 flex items-start justify-between gap-4 hover:opacity-90 transition block"
                  >
                    <div className="space-y-1 min-w-0">
                      <div className="flex items-center gap-2.5">
                        <span className="font-mono text-sm font-semibold text-white">{o.order_number}</span>
                        <span className="text-xs text-slate-300 truncate">{o.customer_name}</span>
                        <StatusBadge status={o.risk_level} />
                      </div>
                      <p className="text-xs text-slate-400 truncate">
                        {shortages.length > 0
                          ? `Missing ${shortages.map((s) => `${s.material_name} (${s.shortage_qty} ${s.unit})`).join(", ")}`
                          : "Tight production timeline"}
                      </p>
                    </div>
                    <div className="text-right shrink-0">
                      <div className={`text-xs font-mono font-semibold ${o.predicted_delay_days > 0 ? "text-red-400" : "text-amber-300"}`}>
                        {o.predicted_delay_days > 0 ? `+${o.predicted_delay_days}d late` : "At risk"}
                      </div>
                      <div className="text-[11px] text-slate-500">Due {formatDateShort(o.crd)}</div>
                    </div>
                  </Link>
                );
              })}
            </div>
          )}
        </div>

        <div className="panel p-6 lg:col-span-5 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-white">Visual Summary</h2>
            <div className="inline-flex rounded-lg bg-[#090E1B] border border-[#1B253B] p-0.5 text-xs">
              {[
                { id: "orders", label: "Orders" },
                { id: "stock", label: "Stock" },
                { id: "trend", label: "Usage" },
              ].map((t) => (
                <button
                  key={t.id}
                  onClick={() => setChartTab(t.id as any)}
                  className={`px-2.5 py-1 rounded-md font-medium transition ${
                    chartTab === t.id ? "bg-blue-600 text-white" : "text-slate-400 hover:text-white"
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>
          </div>

          {chartTab === "orders" && <OrderRiskBarChart data={data.order_risk_distribution} />}
          {chartTab === "stock" && <InventoryHealthChart data={data.inventory_health} />}
          {chartTab === "trend" && <ConsumptionTrendChart data={data.consumption_trend} />}
        </div>
      </div>

      {/* Simple Quick Links Footer */}
      <div className="flex flex-wrap items-center justify-between gap-3 pt-2 text-xs text-slate-400">
        <span>Need to test a supplier delay before deciding?</span>
        <div className="flex items-center gap-4">
          <Link to="/simulation" className="text-cyan-400 hover:underline inline-flex items-center gap-1">
            <FlaskConical className="h-3.5 w-3.5" /> Open What-If Simulator
          </Link>
          <Link to="/reports" className="text-slate-300 hover:text-white">
            Export CSV Reports →
          </Link>
        </div>
      </div>
    </div>
  );
};
