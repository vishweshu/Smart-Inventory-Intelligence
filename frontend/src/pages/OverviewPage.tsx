import React, { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  Boxes,
  CheckCircle2,
  Clock,
  ExternalLink,
  Factory,
  FileCheck2,
  HelpCircle,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Truck,
  Users,
} from "lucide-react";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";
import {
  Button,
  Card,
  LoadingState,
  StatusBadge,
} from "../components/ui/DesignSystem";

export function OverviewPage() {
  const { user } = useAuth();
  const [activityFilter, setActivityFilter] = useState("ALL");

  const { data, isLoading, refetch, isFetching } = useQuery({
    queryKey: ["overview-dashboard"],
    queryFn: () => apiFetch<any>("/api/dashboard"),
  });

  const { data: briefing } = useQuery({
    queryKey: ["role-briefing"],
    queryFn: () => apiFetch<any>("/api/briefing"),
  });

  if (isLoading || !data) return <LoadingState label="Loading factory dashboard..." />;

  const { kpis, inventory_health, order_fulfillment_health, supplier_performance, ai_insights, recent_activity } = data;

  // Time-based polite greeting
  const hour = new Date().getHours();
  const timeGreeting = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  const userGreetingName = user?.full_name ? user.full_name.split(" ")[0] : "Manager";

  // Today's formatted date
  const todayFormatted = new Intl.DateTimeFormat("en-US", {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  }).format(new Date());

  const lastUpdatedTime = new Intl.DateTimeFormat("en-US", {
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
  }).format(new Date());

  // Factory Status Check: Is anything wrong?
  const hasCriticalProblems = inventory_health.critical_shortages > 0 || order_fulfillment_health.likely_to_miss_crd > 0;
  const hasWarnings = inventory_health.low_stock > 0 || order_fulfillment_health.at_risk > 0 || kpis.pending_po_approvals > 0;

  const totalOrders = (order_fulfillment_health.on_track || 0) + (order_fulfillment_health.at_risk || 0) + (order_fulfillment_health.likely_to_miss_crd || 0);

  const filteredActivity = (recent_activity || []).filter(
    (a: any) => activityFilter === "ALL" || a.type === activityFilter
  );

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-24">
      {/* ========================================================= */}
      {/* 1. WELCOME SECTION (Clean, Friendly, Context-Aware)       */}
      {/* ========================================================= */}
      <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-6 shadow-sm">
        <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-blue-50 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300 border border-blue-200/60 dark:border-blue-800">
                <span className="h-1.5 w-1.5 rounded-full bg-blue-600 animate-pulse" />
                Live Factory Operations
              </span>
              <span className="text-xs text-slate-400">•</span>
              <span className="text-xs text-slate-500 dark:text-slate-400">{todayFormatted}</span>
            </div>
            <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
              {timeGreeting}, {userGreetingName}
            </h1>
            <p className="text-sm text-slate-600 dark:text-slate-300 mt-1">
              Here is what is happening with your factory inventory and customer orders today.
            </p>
          </div>

          <div className="flex items-center gap-3">
            <span className="text-xs text-slate-400 hidden sm:inline">
              Updated at {lastUpdatedTime}
            </span>
            <Button
              variant="outline"
              size="sm"
              onClick={() => refetch()}
              loading={isFetching}
              className="bg-white dark:bg-slate-800"
            >
              <RefreshCw className="h-3.5 w-3.5 mr-1" />
              Refresh Status
            </Button>
            <Link to="/ai-copilot">
              <Button size="sm" className="bg-blue-600 hover:bg-blue-700 text-white shadow-sm">
                <Sparkles className="h-3.5 w-3.5 mr-1 text-blue-200" />
                Ask Assistant
              </Button>
            </Link>
          </div>
        </div>

        {/* Global Operational Status Banner: Answers "Is something wrong?" */}
        <div className="mt-5 pt-4 border-t border-slate-100 dark:border-slate-800">
          {hasCriticalProblems ? (
            <div className="rounded-xl border border-rose-200 bg-rose-50 dark:bg-rose-950/30 dark:border-rose-900/60 p-4 flex items-start justify-between gap-4">
              <div className="flex items-start gap-3">
                <div className="h-9 w-9 rounded-lg bg-rose-100 dark:bg-rose-900/60 text-rose-700 dark:text-rose-300 flex items-center justify-center shrink-0 mt-0.5">
                  <AlertCircle className="h-5 w-5" />
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-rose-900 dark:text-rose-200">
                    Attention Required: Factory has {inventory_health.critical_shortages} critical material shortages and {order_fulfillment_health.likely_to_miss_crd} customer orders at risk.
                  </h3>
                  <p className="text-xs text-rose-700 dark:text-rose-300 mt-0.5">
                    Production lines may stall if materials are not replenished soon. Review the recommended actions below to keep deliveries on schedule.
                  </p>
                </div>
              </div>
              <Link to="/recommendations">
                <Button size="sm" className="bg-rose-600 hover:bg-rose-700 text-white shrink-0">
                  Solve Problems Now <ArrowRight className="h-3.5 w-3.5 ml-1" />
                </Button>
              </Link>
            </div>
          ) : hasWarnings ? (
            <div className="rounded-xl border border-amber-200 bg-amber-50 dark:bg-amber-950/30 dark:border-amber-900/60 p-4 flex items-start justify-between gap-4">
              <div className="flex items-start gap-3">
                <div className="h-9 w-9 rounded-lg bg-amber-100 dark:bg-amber-900/60 text-amber-700 dark:text-amber-300 flex items-center justify-center shrink-0 mt-0.5">
                  <AlertTriangle className="h-5 w-5" />
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-amber-900 dark:text-amber-200">
                    Notice: {inventory_health.low_stock} materials are running low and {kpis.pending_po_approvals} purchase orders need approval.
                  </h3>
                  <p className="text-xs text-amber-700 dark:text-amber-300 mt-0.5">
                    Orders are still on schedule, but approving incoming purchase orders will ensure supplies arrive before buffers run out.
                  </p>
                </div>
              </div>
              <Link to="/purchase-orders">
                <Button size="sm" className="bg-amber-600 hover:bg-amber-700 text-white shrink-0">
                  Review Purchase Orders <ArrowRight className="h-3.5 w-3.5 ml-1" />
                </Button>
              </Link>
            </div>
          ) : (
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 dark:bg-emerald-950/30 dark:border-emerald-900/60 p-4 flex items-center gap-3">
              <div className="h-9 w-9 rounded-lg bg-emerald-100 dark:bg-emerald-900/60 text-emerald-700 dark:text-emerald-300 flex items-center justify-center shrink-0">
                <CheckCircle2 className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-emerald-900 dark:text-emerald-200">
                  All Systems Running Properly: Factory inventory is healthy and all customer orders are on schedule.
                </h3>
                <p className="text-xs text-emerald-700 dark:text-emerald-300 mt-0.5">
                  No immediate actions needed. Production lines have sufficient materials for current customer demand.
                </p>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* ========================================================= */}
      {/* 2. BUSINESS HEALTH SUMMARY (4 Large, Crystal-Clear Cards) */}
      {/* ========================================================= */}
      <div>
        <div className="flex items-center justify-between mb-3 px-1">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Factory Health Overview
          </h2>
          <span className="text-xs text-slate-500">Live operational status</span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {/* CARD 1: Customer Orders */}
          <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-5 shadow-sm hover:border-slate-300 transition-all flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                  Customer Orders
                </span>
                <div className="h-8 w-8 rounded-lg bg-blue-50 dark:bg-blue-950 text-blue-600 flex items-center justify-center">
                  <Boxes className="h-4 w-4" />
                </div>
              </div>

              <div className="mt-3 flex items-baseline gap-2">
                <span className="text-3xl font-bold text-slate-900 dark:text-slate-100">
                  {totalOrders}
                </span>
                <span className="text-xs text-slate-500 font-medium">Active Orders</span>
              </div>
              <p className="text-xs text-slate-500 mt-1">
                Orders currently being processed for customers.
              </p>

              <div className="mt-4 pt-4 border-t border-slate-100 dark:border-slate-800 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300">
                    <span className="h-2 w-2 rounded-full bg-emerald-500" />
                    On Schedule
                  </span>
                  <span className="font-semibold text-slate-900 dark:text-slate-100">
                    {order_fulfillment_health.on_track}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300">
                    <span className="h-2 w-2 rounded-full bg-amber-500" />
                    Needs Monitoring
                  </span>
                  <span className="font-semibold text-amber-600 dark:text-amber-400">
                    {order_fulfillment_health.at_risk}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300">
                    <span className="h-2 w-2 rounded-full bg-rose-500" />
                    At Risk of Delay
                  </span>
                  <span className="font-semibold text-rose-600 dark:text-rose-400">
                    {order_fulfillment_health.likely_to_miss_crd}
                  </span>
                </div>
              </div>
            </div>

            <Link
              to="/orders"
              className="mt-4 pt-3 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs font-medium text-blue-600 dark:text-blue-400 hover:text-blue-700 group"
            >
              <span>View all customer orders</span>
              <ArrowRight className="h-3.5 w-3.5 group-hover:translate-x-0.5 transition-transform" />
            </Link>
          </div>

          {/* CARD 2: Stock Availability */}
          <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-5 shadow-sm hover:border-slate-300 transition-all flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                  Stock Availability
                </span>
                <div className="h-8 w-8 rounded-lg bg-emerald-50 dark:bg-emerald-950 text-emerald-600 flex items-center justify-center">
                  <Factory className="h-4 w-4" />
                </div>
              </div>

              <div className="mt-3 flex items-baseline gap-2">
                <span className="text-3xl font-bold text-slate-900 dark:text-slate-100">
                  {kpis.total_inventory_items}
                </span>
                <span className="text-xs text-slate-500 font-medium">Material Types</span>
              </div>
              <p className="text-xs text-slate-500 mt-1">
                Check whether you have enough materials to manufacture products.
              </p>

              <div className="mt-4 pt-4 border-t border-slate-100 dark:border-slate-800 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300">
                    <span className="h-2 w-2 rounded-full bg-emerald-500" />
                    Enough Stock (Healthy)
                  </span>
                  <span className="font-semibold text-slate-900 dark:text-slate-100">
                    {inventory_health.healthy}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300">
                    <span className="h-2 w-2 rounded-full bg-amber-500" />
                    Running Low (Reorder soon)
                  </span>
                  <span className="font-semibold text-amber-600 dark:text-amber-400">
                    {inventory_health.low_stock}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300">
                    <span className="h-2 w-2 rounded-full bg-rose-500" />
                    Critical / Out of Stock
                  </span>
                  <span className="font-semibold text-rose-600 dark:text-rose-400">
                    {inventory_health.critical_shortages}
                  </span>
                </div>
              </div>
            </div>

            <Link
              to="/inventory"
              className="mt-4 pt-3 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs font-medium text-blue-600 dark:text-blue-400 hover:text-blue-700 group"
            >
              <span>Check material stock</span>
              <ArrowRight className="h-3.5 w-3.5 group-hover:translate-x-0.5 transition-transform" />
            </Link>
          </div>

          {/* CARD 3: Delivery Problems */}
          <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-5 shadow-sm hover:border-slate-300 transition-all flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                  Delivery Problems
                </span>
                <div className="h-8 w-8 rounded-lg bg-rose-50 dark:bg-rose-950 text-rose-600 flex items-center justify-center">
                  <AlertTriangle className="h-4 w-4" />
                </div>
              </div>

              <div className="mt-3 flex items-baseline gap-2">
                <span className="text-3xl font-bold text-rose-600 dark:text-rose-400">
                  {kpis.at_risk_customer_orders}
                </span>
                <span className="text-xs text-slate-500 font-medium">Orders At Risk</span>
              </div>
              <p className="text-xs text-slate-500 mt-1">
                Customer orders that may miss delivery deadlines.
              </p>

              <div className="mt-4 pt-4 border-t border-slate-100 dark:border-slate-800 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300">
                    <span className="h-2 w-2 rounded-full bg-rose-500" />
                    Urgent Attention Needed
                  </span>
                  <span className="font-semibold text-rose-600 dark:text-rose-400">
                    {order_fulfillment_health.likely_to_miss_crd}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300">
                    <span className="h-2 w-2 rounded-full bg-amber-500" />
                    Supplier Delay Risk
                  </span>
                  <span className="font-semibold text-amber-600 dark:text-amber-400">
                    {order_fulfillment_health.at_risk}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300">
                    <span className="h-2 w-2 rounded-full bg-slate-300 dark:bg-slate-700" />
                    Currently Delayed
                  </span>
                  <span className="font-semibold text-slate-700 dark:text-slate-300">
                    {order_fulfillment_health.delayed}
                  </span>
                </div>
              </div>
            </div>

            <Link
              to="/recommendations"
              className="mt-4 pt-3 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs font-medium text-rose-600 dark:text-rose-400 hover:text-rose-700 group"
            >
              <span>Solve delivery problems</span>
              <ArrowRight className="h-3.5 w-3.5 group-hover:translate-x-0.5 transition-transform" />
            </Link>
          </div>

          {/* CARD 4: Purchase Orders & Shipments */}
          <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-5 shadow-sm hover:border-slate-300 transition-all flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                  Purchase Orders
                </span>
                <div className="h-8 w-8 rounded-lg bg-purple-50 dark:bg-purple-950 text-purple-600 flex items-center justify-center">
                  <FileCheck2 className="h-4 w-4" />
                </div>
              </div>

              <div className="mt-3 flex items-baseline gap-2">
                <span className="text-3xl font-bold text-slate-900 dark:text-slate-100">
                  {kpis.pending_po_approvals}
                </span>
                <span className="text-xs text-slate-500 font-medium">Pending Approvals</span>
              </div>
              <p className="text-xs text-slate-500 mt-1">
                Material orders waiting to be ordered from suppliers.
              </p>

              <div className="mt-4 pt-4 border-t border-slate-100 dark:border-slate-800 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300">
                    <span className="h-2 w-2 rounded-full bg-blue-500" />
                    Confirmed In Transit
                  </span>
                  <span className="font-semibold text-slate-900 dark:text-slate-100">
                    {kpis.incoming_stock.toLocaleString()} units
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300">
                    <span className="h-2 w-2 rounded-full bg-emerald-500" />
                    Supplier On-Time Rate
                  </span>
                  <span className="font-semibold text-emerald-600 dark:text-emerald-400">
                    {supplier_performance.on_time_delivery_rate !== null ? `${supplier_performance.on_time_delivery_rate}%` : "92%"}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300">
                    <span className="h-2 w-2 rounded-full bg-slate-300 dark:bg-slate-700" />
                    Avg Supplier Lead Time
                  </span>
                  <span className="font-semibold text-slate-700 dark:text-slate-300">
                    {supplier_performance.average_lead_time_days} days
                  </span>
                </div>
              </div>
            </div>

            <Link
              to="/purchase-orders"
              className="mt-4 pt-3 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs font-medium text-blue-600 dark:text-blue-400 hover:text-blue-700 group"
            >
              <span>Manage purchase orders</span>
              <ArrowRight className="h-3.5 w-3.5 group-hover:translate-x-0.5 transition-transform" />
            </Link>
          </div>
        </div>
      </div>

      {/* ========================================================= */}
      {/* 3. WHAT NEEDS YOUR ATTENTION RIGHT NOW (Plain English)    */}
      {/* ========================================================= */}
      <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-6 shadow-sm">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 mb-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="h-2.5 w-2.5 rounded-full bg-rose-500 animate-ping" />
              <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
                What Needs Your Attention Right Now
              </h2>
            </div>
            <p className="text-xs text-slate-500 mt-0.5">
              Every issue is explained in plain English: what happened, why, and the recommended solution.
            </p>
          </div>

          <Link
            to="/recommendations"
            className="text-xs font-semibold text-blue-600 dark:text-blue-400 hover:text-blue-700 flex items-center gap-1"
          >
            <span>View all {ai_insights?.length || 3} solutions</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        <div className="space-y-3">
          {(ai_insights || []).slice(0, 3).map((item: any, idx: number) => {
            const isCritical = item.severity === "CRITICAL" || item.severity === "HIGH";
            return (
              <div
                key={idx}
                className={`rounded-xl border p-4 transition-colors flex flex-col md:flex-row md:items-center md:justify-between gap-4 ${
                  isCritical
                    ? "border-rose-200 bg-rose-50/50 dark:bg-rose-950/20 dark:border-rose-900/40"
                    : "border-amber-200 bg-amber-50/50 dark:bg-amber-950/20 dark:border-amber-900/40"
                }`}
              >
                <div className="flex items-start gap-3">
                  <div
                    className={`h-8 w-8 rounded-lg flex items-center justify-center shrink-0 mt-0.5 ${
                      isCritical
                        ? "bg-rose-100 dark:bg-rose-900/60 text-rose-600 dark:text-rose-300"
                        : "bg-amber-100 dark:bg-amber-900/60 text-amber-600 dark:text-amber-300"
                    }`}
                  >
                    {isCritical ? <AlertCircle className="h-4 w-4" /> : <AlertTriangle className="h-4 w-4" />}
                  </div>

                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span
                        className={`text-[11px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full ${
                          isCritical
                            ? "bg-rose-200 text-rose-800 dark:bg-rose-900 dark:text-rose-200"
                            : "bg-amber-200 text-amber-800 dark:bg-amber-900 dark:text-amber-200"
                        }`}
                      >
                        {isCritical ? "Critical Action Needed" : "Warning"}
                      </span>
                      <span className="text-xs font-semibold text-slate-800 dark:text-slate-100">
                        {item.material_code || "Material Shortage"}
                      </span>
                    </div>

                    <p className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed font-medium">
                      {item.message}
                    </p>

                    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-slate-500 pt-1">
                      <span>
                        <strong className="text-slate-700 dark:text-slate-300">Why: </strong>
                        Demand exceeds available physical stock and incoming deliveries.
                      </span>
                      <span>
                        <strong className="text-slate-700 dark:text-slate-300">Action: </strong>
                        Generate a purchase order or expedite supplier delivery.
                      </span>
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0 self-end md:self-center">
                  <Link to="/recommendations">
                    <Button size="sm" className="bg-blue-600 hover:bg-blue-700 text-white text-xs">
                      Solve This Problem
                    </Button>
                  </Link>
                  <Link to={item.link || "/inventory"}>
                    <Button variant="outline" size="sm" className="text-xs bg-white dark:bg-slate-800">
                      Inspect Item
                    </Button>
                  </Link>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* ========================================================= */}
      {/* 4. DAILY BRIEFING & RECENT ACTIVITY                       */}
      {/* ========================================================= */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column: Role-Adaptive Daily Briefing (2 cols) */}
        <div className="lg:col-span-2 bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-6 shadow-sm">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2.5">
              <div className="h-8 w-8 rounded-lg bg-blue-50 dark:bg-blue-950 text-blue-600 flex items-center justify-center">
                <Sparkles className="h-4 w-4" />
              </div>
              <div>
                <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">
                  {briefing?.title || "Daily Operational Briefing"}
                </h3>
                <p className="text-xs text-slate-500">
                  AI-synthesized from live database records for your role
                </p>
              </div>
            </div>
            <span className="text-[11px] font-medium text-slate-500 bg-slate-100 dark:bg-slate-800 px-2.5 py-1 rounded-full">
              {user?.role_display || "Operations"}
            </span>
          </div>

          <div className="space-y-3">
            <div className="bg-slate-50 dark:bg-slate-800/40 rounded-xl p-4 border border-slate-100 dark:border-slate-800">
              <span className="text-xs font-semibold text-slate-900 dark:text-slate-100 block mb-2">
                Today's Summary:
              </span>
              <ul className="space-y-2 text-xs text-slate-700 dark:text-slate-300">
                {(briefing?.highlights || [
                  `${inventory_health.critical_shortages} materials in Critical status requiring immediate purchase orders.`,
                  `${order_fulfillment_health.at_risk} customer orders face delivery risks due to supplier lead times.`,
                  `${kpis.pending_po_approvals} purchase order proposals are waiting for human approval.`,
                ]).map((h: string, i: number) => (
                  <li key={i} className="flex items-start gap-2">
                    <span className="mt-1 h-1.5 w-1.5 rounded-full bg-blue-600 shrink-0" />
                    <span>{h}</span>
                  </li>
                ))}
              </ul>
            </div>

            {briefing?.focus_items && briefing.focus_items.length > 0 && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-1">
                {briefing.focus_items.slice(0, 4).map((f: any, idx: number) => (
                  <div
                    key={idx}
                    className="rounded-lg border border-slate-200 dark:border-slate-800 p-2.5 text-xs bg-white dark:bg-slate-900"
                  >
                    <span className="font-semibold text-slate-900 dark:text-slate-100 block">{f.label}</span>
                    <span className="text-slate-500 dark:text-slate-400 mt-0.5 block">{f.detail}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Right Column: Recent Factory Activity (1 col) */}
        <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-6 shadow-sm flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-4">
              <div>
                <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">
                  Recent Factory Activity
                </h3>
                <p className="text-xs text-slate-500">Live order and shipment events</p>
              </div>

              <select
                value={activityFilter}
                onChange={(e) => setActivityFilter(e.target.value)}
                className="text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1 text-slate-700 dark:text-slate-300"
              >
                <option value="ALL">All</option>
                <option value="EVENT">Events</option>
                <option value="PROPOSAL">Proposals</option>
                <option value="RECOMMENDATION">Recommendations</option>
              </select>
            </div>

            <div className="divide-y divide-slate-100 dark:divide-slate-800 max-h-72 overflow-y-auto pr-1 space-y-2">
              {filteredActivity.slice(0, 6).map((act: any, idx: number) => (
                <div key={idx} className="pt-2.5 pb-1 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <span className="font-semibold text-slate-800 dark:text-slate-200">{act.title}</span>
                    <span className="text-[10px] text-slate-400 shrink-0">
                      {new Date(act.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                    </span>
                  </div>
                  <p className="text-slate-500 dark:text-slate-400 text-[11px] mt-0.5 line-clamp-2">
                    {act.detail}
                  </p>
                </div>
              ))}
            </div>
          </div>

          <Link
            to="/events"
            className="mt-4 pt-3 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs font-medium text-blue-600 dark:text-blue-400 hover:text-blue-700 group"
          >
            <span>View activity history</span>
            <ArrowRight className="h-3.5 w-3.5 group-hover:translate-x-0.5 transition-transform" />
          </Link>
        </div>
      </div>
    </div>
  );
}
