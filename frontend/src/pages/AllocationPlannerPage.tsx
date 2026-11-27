import React, { useState, useMemo } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Check,
  Play,
  RotateCcw,
  Sparkles,
  HelpCircle,
  AlertCircle,
  CheckCircle2,
  Filter,
  Search,
  ArrowRight,
  ShieldCheck,
  Calendar,
  Layers,
  ChevronDown,
  ChevronUp,
} from "lucide-react";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";
import {
  Button,
  Card,
  ConfirmModal,
  LoadingState,
  PageHeader,
  StatusBadge,
  InfoTooltip,
} from "../components/ui/DesignSystem";

export function AllocationPlannerPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [simulationResult, setSimulationResult] = useState<any | null>(null);
  const [confirmCommitOpen, setConfirmCommitOpen] = useState(false);
  const [tieBreaker, setTieBreaker] = useState<"crd_first" | "priority_first">("crd_first");
  const [feedback, setFeedback] = useState("");
  const [showExplainer, setShowExplainer] = useState(false);
  const [filterType, setFilterType] = useState<"all" | "shortage" | "fulfilled">("all");
  const [searchTerm, setSearchTerm] = useState("");

  const { data: current, isLoading } = useQuery({
    queryKey: ["current-allocations"],
    queryFn: () => apiFetch<any>("/api/allocations/current"),
  });

  const canRun = ["INVENTORY_PLANNER", "ADMIN"].includes(user?.role_name || "");

  const policyOverride =
    tieBreaker === "priority_first"
      ? { sort_keys: ["priority_rank", "crd_date", "order_created_at"], version: "sim-priority-first" }
      : { sort_keys: ["crd_date", "priority_rank", "order_created_at"], version: "default-crd-priority-ts" };

  const simMut = useMutation({
    mutationFn: () =>
      apiFetch<any>("/api/allocations/run", {
        method: "POST",
        body: JSON.stringify({ simulate: true, policy: policyOverride }),
      }),
    onSuccess: (res) => {
      setSimulationResult(res);
      setFeedback("Simulation preview is ready! Review the before-and-after results below. No database records have been altered.");
    },
  });

  const commitMut = useMutation({
    mutationFn: () =>
      apiFetch<any>("/api/allocations/run", {
        method: "POST",
        body: JSON.stringify({ simulate: false, policy: policyOverride }),
      }),
    onSuccess: () => {
      setConfirmCommitOpen(false);
      setSimulationResult(null);
      setFeedback("Allocation committed successfully! Live stock balances and order delivery risks have been updated.");
      void qc.invalidateQueries();
    },
  });

  const rows = simulationResult ? simulationResult.allocations : current?.allocations || [];

  // Filtered rows
  const filteredRows = useMemo(() => {
    return rows.filter((r: any) => {
      const matchesSearch =
        searchTerm === "" ||
        r.order_code.toLowerCase().includes(searchTerm.toLowerCase()) ||
        r.customer_name.toLowerCase().includes(searchTerm.toLowerCase()) ||
        r.material_code.toLowerCase().includes(searchTerm.toLowerCase()) ||
        r.material_name.toLowerCase().includes(searchTerm.toLowerCase());

      if (!matchesSearch) return false;

      if (filterType === "shortage") {
        return r.unfulfilled_qty > 0;
      }
      if (filterType === "fulfilled") {
        return r.unfulfilled_qty === 0;
      }
      return true;
    });
  }, [rows, filterType, searchTerm]);

  // High-level statistics
  const stats = useMemo(() => {
    const totalLines = rows.length;
    const fulfilledLines = rows.filter((r: any) => r.unfulfilled_qty === 0).length;
    const shortageLines = totalLines - fulfilledLines;
    const totalRequired = rows.reduce((acc: number, r: any) => acc + (r.required_qty || 0), 0);
    const totalAllocated = rows.reduce((acc: number, r: any) => acc + (r.allocated_qty || 0), 0);
    const fulfillmentRate = totalRequired > 0 ? Math.round((totalAllocated / totalRequired) * 100) : 100;

    return {
      totalLines,
      fulfilledLines,
      shortageLines,
      fulfillmentRate,
      totalAllocated,
      totalRequired,
    };
  }, [rows]);

  if (isLoading) return <LoadingState label="Loading inventory allocation planner..." />;

  return (
    <div className="space-y-6">
      {/* Header with actions */}
      <PageHeader
        title="Stock Forecast & Allocation"
        description="Check whether you have enough stock to fulfill upcoming customer orders. Preview and assign materials fairly."
        actions={
          canRun && (
            <div className="flex flex-wrap items-center gap-2">
              <div className="flex items-center gap-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 shadow-sm text-xs">
                <span className="text-slate-500 font-medium">Priority Rule:</span>
                <select
                  value={tieBreaker}
                  onChange={(e) => setTieBreaker(e.target.value as any)}
                  className="bg-transparent font-semibold text-slate-800 dark:text-slate-200 focus:outline-none cursor-pointer"
                >
                  <option value="crd_first">Earliest Delivery Date (CRD First)</option>
                  <option value="priority_first">VIP Customer Tier First</option>
                </select>
              </div>

              <Button
                variant="outline"
                size="sm"
                onClick={() => simMut.mutate()}
                loading={simMut.isPending}
                className="shadow-sm"
              >
                <Play className="h-3.5 w-3.5 text-blue-600" />
                Run Simulation (Preview)
              </Button>

              <Button
                variant="primary"
                size="sm"
                onClick={() => setConfirmCommitOpen(true)}
                className="shadow-sm"
              >
                <Check className="h-3.5 w-3.5" />
                Commit Allocation
              </Button>
            </div>
          )
        }
      />

      {/* Banner / Feedback */}
      {feedback && (
        <div className="rounded-xl border border-blue-200 bg-blue-50/90 dark:bg-blue-950/40 p-4 text-xs font-medium text-[#172554] dark:text-blue-200 flex items-center justify-between shadow-sm">
          <div className="flex items-center gap-2.5">
            <Sparkles className="h-4 w-4 text-[#2563EB] shrink-0" />
            <span>{feedback}</span>
          </div>
          {simulationResult && (
            <button
              onClick={() => setSimulationResult(null)}
              className="inline-flex items-center gap-1 font-semibold text-[#2563EB] hover:underline"
            >
              <RotateCcw className="h-3.5 w-3.5" /> Discard simulation
            </button>
          )}
        </div>
      )}

      {/* Quick Visual 3-Step Guide (Easy to understand for non-technical users) */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm relative overflow-hidden">
          <div className="flex items-center gap-3">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-50 dark:bg-blue-950 text-blue-600 font-bold text-sm">
              1
            </span>
            <div>
              <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Deterministic Ranking</h4>
              <p className="text-xs text-slate-500 mt-0.5">Orders with earliest delivery dates get first dibs on stock.</p>
            </div>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm relative overflow-hidden">
          <div className="flex items-center gap-3">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-50 dark:bg-indigo-950 text-indigo-600 font-bold text-sm">
              2
            </span>
            <div>
              <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Safe Simulation</h4>
              <p className="text-xs text-slate-500 mt-0.5">Test order matching with zero risk to live production inventory.</p>
            </div>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm relative overflow-hidden">
          <div className="flex items-center gap-3">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-50 dark:bg-emerald-950 text-emerald-600 font-bold text-sm">
              3
            </span>
            <div>
              <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Audit & Commit</h4>
              <p className="text-xs text-slate-500 mt-0.5">Lock in allocations with a single click to trigger warehouse picks.</p>
            </div>
          </div>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
            <span>Material Requirements</span>
            <Layers className="h-4 w-4 text-slate-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900 dark:text-slate-100">
            {stats.totalLines}
          </div>
          <div className="text-[11px] text-slate-400 mt-1">Across all active customer orders</div>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm">
          <div className="flex items-center justify-between text-emerald-600 text-xs font-medium">
            <span>Fully Fulfilled</span>
            <CheckCircle2 className="h-4 w-4 text-emerald-500" />
          </div>
          <div className="mt-2 text-2xl font-bold text-emerald-600">
            {stats.fulfilledLines}
          </div>
          <div className="text-[11px] text-slate-400 mt-1">100% of material requirements covered</div>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm">
          <div className="flex items-center justify-between text-amber-600 text-xs font-medium">
            <span>Shortages / At Risk</span>
            <AlertCircle className="h-4 w-4 text-amber-500" />
          </div>
          <div className="mt-2 text-2xl font-bold text-amber-600">
            {stats.shortageLines}
          </div>
          <div className="text-[11px] text-slate-400 mt-1">Waiting on incoming supplier deliveries</div>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm">
          <div className="flex items-center justify-between text-blue-600 text-xs font-medium">
            <span>Fulfillment Rate</span>
            <ShieldCheck className="h-4 w-4 text-blue-500" />
          </div>
          <div className="mt-2 text-2xl font-bold text-blue-600">
            {stats.fulfillmentRate}%
          </div>
          <div className="w-full bg-slate-100 dark:bg-slate-800 rounded-full h-1.5 mt-2 overflow-hidden">
            <div
              className="bg-blue-600 h-1.5 rounded-full transition-all duration-300"
              style={{ width: `${stats.fulfillmentRate}%` }}
            />
          </div>
        </div>
      </div>

      {/* Accordion / Expandable Guide: How the allocation rules work */}
      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden shadow-sm">
        <button
          onClick={() => setShowExplainer(!showExplainer)}
          className="w-full flex items-center justify-between p-4 text-left hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors"
        >
          <div className="flex items-center gap-2.5">
            <HelpCircle className="h-4 w-4 text-[#2563EB]" />
            <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              How does ClarityStock allocate inventory? (Click to view policy rules)
            </span>
          </div>
          {showExplainer ? (
            <ChevronUp className="h-4 w-4 text-slate-400" />
          ) : (
            <ChevronDown className="h-4 w-4 text-slate-400" />
          )}
        </button>

        {showExplainer && (
          <div className="border-t border-slate-100 dark:border-slate-800 p-5 bg-slate-50/50 dark:bg-slate-900/40 text-xs text-slate-600 dark:text-slate-300 space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="p-3.5 bg-white dark:bg-slate-800 rounded-lg border border-slate-200 dark:border-slate-700">
                <span className="font-semibold text-slate-900 dark:text-slate-100 block mb-1">
                  Rule 1: Guaranteed Supply Only (No Phantom Stock)
                </span>
                Inventory is only allocated from <strong>On-Hand Physical Stock</strong> plus <strong>Confirmed Purchase Orders</strong>. Speculative or draft POs are never counted as available supply.
              </div>
              <div className="p-3.5 bg-white dark:bg-slate-800 rounded-lg border border-slate-200 dark:border-slate-700">
                <span className="font-semibold text-slate-900 dark:text-slate-100 block mb-1">
                  Rule 2: Zero Double-Allocation
                </span>
                Once a material quantity is assigned to an order line, it is deducted immediately from the pool. It can never be promised to another order.
              </div>
              <div className="p-3.5 bg-white dark:bg-slate-800 rounded-lg border border-slate-200 dark:border-slate-700">
                <span className="font-semibold text-slate-900 dark:text-slate-100 block mb-1">
                  Rule 3: Deterministic Order Sequence
                </span>
                Orders are sorted strictly by:
                <ol className="list-decimal list-inside mt-1.5 space-y-0.5 text-slate-500 dark:text-slate-400">
                  <li><strong>Customer Request Date (CRD):</strong> Earliest required order is served first.</li>
                  <li><strong>Priority Tier:</strong> High-priority customers serve as tie-breakers.</li>
                  <li><strong>Timestamp:</strong> Order creation timestamp resolves any remaining ties.</li>
                </ol>
              </div>
              <div className="p-3.5 bg-white dark:bg-slate-800 rounded-lg border border-slate-200 dark:border-slate-700">
                <span className="font-semibold text-slate-900 dark:text-slate-100 block mb-1">
                  Rule 4: Full Transparency
                </span>
                Every row in the table below shows the exact reason why it received materials or why it was left short, empowering planners to make informed procurement decisions.
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Before and After Comparison (shown during simulation) */}
      {simulationResult && (
        <Card
          className="border-2 border-[#2563EB] shadow-md"
          title="Simulation Comparison (Preview Mode)"
          subtitle="Showing what will happen before and after committing this allocation"
        >
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div>
              <h4 className="text-xs font-semibold text-slate-900 dark:text-slate-100 mb-2 flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-blue-600" />
                Customer Order Status Impact
              </h4>
              <div className="max-h-56 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800 text-xs border rounded-lg p-2 bg-slate-50/50 dark:bg-slate-900/50">
                {simulationResult.order_comparison.map((c: any) => (
                  <div key={c.order_code} className="py-2 flex items-center justify-between">
                    <span className="font-semibold text-slate-800 dark:text-slate-200">{c.order_code}</span>
                    <div className="flex items-center gap-2">
                      <StatusBadge status={c.before_allocation_status} />
                      <ArrowRight className="h-3.5 w-3.5 text-slate-400" />
                      <StatusBadge status={c.after_allocation_status} />
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div>
              <h4 className="text-xs font-semibold text-slate-900 dark:text-slate-100 mb-2 flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-emerald-600" />
                Warehouse Material Pool Impact
              </h4>
              <div className="max-h-56 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800 text-xs border rounded-lg p-2 bg-slate-50/50 dark:bg-slate-900/50">
                {simulationResult.material_comparison.slice(0, 10).map((m: any) => (
                  <div key={m.material_code} className="py-2 flex items-center justify-between">
                    <span>
                      <strong className="text-slate-900 dark:text-slate-100">{m.material_code}</strong> ({m.name})
                    </span>
                    <span className="font-mono text-slate-600 dark:text-slate-300">
                      {m.allocated_before} → <strong className="text-blue-600 dark:text-blue-400">{m.allocated_after}</strong> / {m.pool_total} pool
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </Card>
      )}

      {/* Main Allocation Table with search & filters */}
      <Card
        title={
          <div className="flex items-center gap-2">
            <span>{simulationResult ? "Simulated Allocation Sequence" : "Current Committed Allocation"}</span>
            <span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-[11px] font-normal text-slate-600 dark:text-slate-400">
              {filteredRows.length} {filteredRows.length === 1 ? "line" : "lines"}
            </span>
          </div>
        }
        subtitle="Ordered by allocation sequence. Higher priority orders reserve materials first."
        action={
          <div className="flex flex-wrap items-center gap-2">
            {/* Search */}
            <div className="relative">
              <Search className="h-3.5 w-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                placeholder="Search order or material..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="pl-8 pr-3 py-1 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 w-44 focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
            </div>

            {/* Quick Filters */}
            <div className="flex items-center rounded-lg border border-slate-200 dark:border-slate-700 p-0.5 bg-slate-50 dark:bg-slate-800 text-xs">
              <button
                onClick={() => setFilterType("all")}
                className={`px-2.5 py-1 rounded-md transition-colors ${
                  filterType === "all"
                    ? "bg-white dark:bg-slate-900 font-semibold text-slate-900 dark:text-slate-100 shadow-xs"
                    : "text-slate-500 hover:text-slate-900 dark:hover:text-slate-100"
                }`}
              >
                All
              </button>
              <button
                onClick={() => setFilterType("shortage")}
                className={`px-2.5 py-1 rounded-md transition-colors ${
                  filterType === "shortage"
                    ? "bg-white dark:bg-slate-900 font-semibold text-amber-600 shadow-xs"
                    : "text-slate-500 hover:text-amber-600"
                }`}
              >
                Shortages Only
              </button>
              <button
                onClick={() => setFilterType("fulfilled")}
                className={`px-2.5 py-1 rounded-md transition-colors ${
                  filterType === "fulfilled"
                    ? "bg-white dark:bg-slate-900 font-semibold text-emerald-600 shadow-xs"
                    : "text-slate-500 hover:text-emerald-600"
                }`}
              >
                Fulfilled
              </button>
            </div>
          </div>
        }
      >
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                <th className="py-3 pr-3 font-semibold w-16">
                  Rank <InfoTooltip term="Sequence Rank" explanation="The order sequence in which materials were assigned. Rank #1 gets fulfilled first." />
                </th>
                <th className="py-3 pr-3 font-semibold">Order</th>
                <th className="py-3 pr-3 font-semibold">
                  CRD <InfoTooltip term="Customer Request Date (CRD)" explanation="The date promised to the customer. Earlier dates receive higher priority." />
                </th>
                <th className="py-3 pr-3 font-semibold">Material</th>
                <th className="py-3 pr-3 text-right font-semibold">Required</th>
                <th className="py-3 pr-3 text-right font-semibold">Allocated</th>
                <th className="py-3 pr-3 text-right font-semibold">Shortage</th>
                <th className="py-3 pr-3 font-semibold w-24">Coverage</th>
                <th className="py-3 font-semibold">Reasoning</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {filteredRows.length === 0 ? (
                <tr>
                  <td colSpan={9} className="py-8 text-center text-slate-400">
                    No matching allocation lines found. Try adjusting your search or filter.
                  </td>
                </tr>
              ) : (
                filteredRows.map((r: any, idx: number) => {
                  const coveragePercent = r.required_qty > 0 ? Math.round((r.allocated_qty / r.required_qty) * 100) : 100;
                  const isFull = r.unfulfilled_qty === 0;

                  return (
                    <tr
                      key={`${r.order_code}-${r.material_code}-${idx}`}
                      className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40 transition-colors"
                    >
                      <td className="py-3 pr-3 font-bold text-slate-700 dark:text-slate-300">
                        #{r.sequence_rank}
                      </td>

                      <td className="py-3 pr-3">
                        <Link
                          to={`/orders/${r.order_code}`}
                          className="font-semibold text-[#2563EB] hover:underline"
                        >
                          {r.order_code}
                        </Link>
                        <div className="text-[11px] text-slate-500">
                          {r.customer_name} • <span className="font-medium text-slate-700 dark:text-slate-300">{r.priority_label}</span>
                        </div>
                      </td>

                      <td className="py-3 pr-3 text-slate-600 dark:text-slate-300 font-medium">
                        {r.crd_date}
                      </td>

                      <td className="py-3 pr-3">
                        <Link
                          to={`/inventory/${r.material_code}`}
                          className="font-medium text-[#2563EB] hover:underline"
                        >
                          {r.material_code}
                        </Link>
                        <div className="text-[11px] text-slate-400 truncate max-w-xs">{r.material_name}</div>
                      </td>

                      <td className="py-3 pr-3 text-right tabular-nums font-medium text-slate-800 dark:text-slate-200">
                        {r.required_qty} <span className="text-[10px] text-slate-400">{r.unit}</span>
                      </td>

                      <td className="py-3 pr-3 text-right tabular-nums font-semibold text-[#16A34A]">
                        {r.allocated_qty} <span className="text-[10px] text-slate-400">{r.unit}</span>
                      </td>

                      <td
                        className={`py-3 pr-3 text-right tabular-nums font-semibold ${
                          r.unfulfilled_qty > 0 ? "text-[#DC2626]" : "text-slate-400"
                        }`}
                      >
                        {r.unfulfilled_qty > 0 ? `${r.unfulfilled_qty} ${r.unit}` : "0"}
                      </td>

                      <td className="py-3 pr-3">
                        <div className="flex items-center gap-1.5">
                          <div className="w-14 bg-slate-100 dark:bg-slate-800 rounded-full h-1.5 overflow-hidden">
                            <div
                              className={`h-1.5 rounded-full ${isFull ? "bg-emerald-500" : coveragePercent > 0 ? "bg-amber-500" : "bg-red-500"}`}
                              style={{ width: `${coveragePercent}%` }}
                            />
                          </div>
                          <span className={`text-[10px] font-bold ${isFull ? "text-emerald-600" : coveragePercent > 0 ? "text-amber-600" : "text-red-500"}`}>
                            {coveragePercent}%
                          </span>
                        </div>
                      </td>

                      <td className="py-3 text-slate-600 dark:text-slate-300 max-w-md">
                        <div className="flex items-start gap-1.5">
                          {isFull ? (
                            <span className="shrink-0 mt-0.5 inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
                              Fulfilled
                            </span>
                          ) : (
                            <span className="shrink-0 mt-0.5 inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-medium bg-red-50 text-red-700 border border-red-200">
                              Shortage
                            </span>
                          )}
                          <span className="text-[11px] leading-relaxed text-slate-600 dark:text-slate-400">
                            {r.allocation_reason}
                          </span>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Commit Confirmation Modal */}
      <ConfirmModal
        open={confirmCommitOpen}
        title="Commit Material Allocation"
        description="This will lock in the current allocation plan: warehouse stock will be reserved, order statuses will be updated, and delivery risk scores will be recalculated across the platform."
        confirmLabel="Commit Allocation"
        variant="primary"
        loading={commitMut.isPending}
        onConfirm={() => commitMut.mutate()}
        onClose={() => setConfirmCommitOpen(false)}
      />
    </div>
  );
}
