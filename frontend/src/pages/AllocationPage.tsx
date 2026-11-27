import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { GitBranch, Lock, RefreshCw, Unlock } from "lucide-react";
import { ErrorState, LoadingState, PageHeader, StatusBadge } from "../components/ui";
import { apiRequest, formatDateShort } from "../services/api";

export const AllocationPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [simPolicy, setSimPolicy] = useState("HIGHEST_VALUE");
  const [boostOrder, setBoostOrder] = useState("");
  const [simResult, setSimResult] = useState<any>(null);

  const { data: rows, isLoading, error, refetch } = useQuery({
    queryKey: ["allocations"],
    queryFn: () => apiRequest<any[]>("/allocations"),
  });

  const recalcMutation = useMutation({
    mutationFn: () => apiRequest("/allocations/recalculate", { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries(),
  });

  const lockMutation = useMutation({
    mutationFn: ({ orderId, lock }: { orderId: number; lock: boolean }) =>
      apiRequest(`/allocations/lock/${orderId}?lock=${lock}`, { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries(),
  });

  const simMutation = useMutation({
    mutationFn: () =>
      apiRequest("/allocations/simulate", {
        method: "POST",
        body: JSON.stringify({
          policy: simPolicy,
          prioritize_order_number: boostOrder || null,
        }),
      }),
    onSuccess: (res) => setSimResult(res),
  });

  if (isLoading) return <LoadingState label="Loading priority allocation matrix..." />;
  if (error) return <ErrorState message={(error as Error).message} onRetry={() => refetch()} />;

  const uniqueOrders = Array.from(new Set((rows || []).map((r) => r.order_number)));

  return (
    <div className="space-y-5">
      <PageHeader
        title="Transparent Material Allocation Engine"
        subtitle="Policy: 1. Earliest CRD → 2. Earliest Order Date → 3. Order ID • Prevents over-allocation & preserves locked reservations"
        actions={
          <button
            onClick={() => recalcMutation.mutate()}
            disabled={recalcMutation.isPending}
            className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-xs font-medium text-white flex items-center gap-1.5"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${recalcMutation.isPending ? "animate-spin" : ""}`} />
            Recalculate Allocations
          </button>
        }
      />

      {/* Visual Allocation Simulator */}
      <div className="panel p-4 space-y-3">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 text-xs font-semibold text-cyan-400 uppercase tracking-wider">
              <GitBranch className="h-4 w-4" />
              <span>Visual Allocation Simulator (Non-Destructive Comparison)</span>
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              Compare current CRD-first policy against alternative prioritization policies before committing changes.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={simPolicy}
              onChange={(e) => setSimPolicy(e.target.value)}
              className="px-2.5 py-1.5 rounded bg-[#090E1B] border border-[#1B253B] text-xs text-white"
            >
              <option value="HIGHEST_VALUE">Highest Order Value First</option>
              <option value="SHORTEST_LEAD_TIME">Shortest Production Lead Time</option>
              <option value="EARLIEST_CRD">Default: Earliest CRD First</option>
            </select>
            <select
              value={boostOrder}
              onChange={(e) => setBoostOrder(e.target.value)}
              className="px-2.5 py-1.5 rounded bg-[#090E1B] border border-[#1B253B] text-xs text-white"
            >
              <option value="">No manual order boost</option>
              {uniqueOrders.map((num) => (
                <option key={num} value={num}>Prioritize {num}</option>
              ))}
            </select>
            <button
              onClick={() => simMutation.mutate()}
              disabled={simMutation.isPending}
              className="px-3 py-1.5 rounded bg-cyan-600 hover:bg-cyan-500 text-xs font-semibold text-slate-950"
            >
              Run Comparison
            </button>
          </div>
        </div>

        {simResult && (
          <div className="pt-3 border-t border-[#1B253B] space-y-3">
            <div className="flex flex-wrap gap-4 text-xs">
              <div className="px-3 py-2 rounded bg-[#090E1B] border border-[#1B253B]">
                Current High/Critical Orders:{" "}
                <strong className="font-mono text-amber-400">{simResult.at_risk_before}</strong>
              </div>
              <div className="px-3 py-2 rounded bg-[#090E1B] border border-[#1B253B]">
                Simulated High/Critical Orders:{" "}
                <strong className="font-mono text-cyan-400">{simResult.at_risk_after}</strong>
              </div>
            </div>
            <div className="overflow-x-auto max-h-56 overflow-y-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="border-b border-[#1B253B] text-[11px] text-slate-400 uppercase">
                    <th className="py-1.5 px-2">Order</th>
                    <th className="py-1.5 px-2">Rank (Now → Sim)</th>
                    <th className="py-1.5 px-2">Allocation (Now → Sim)</th>
                    <th className="py-1.5 px-2">Risk (Now → Sim)</th>
                    <th className="py-1.5 px-2">Simulated Shortages</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1B253B]/60">
                  {simResult.orders.slice(0, 10).map((o: any) => (
                    <tr key={o.order_number}>
                      <td className="py-1.5 px-2 font-mono text-white">{o.order_number}</td>
                      <td className="py-1.5 px-2 font-mono text-slate-300">
                        #{o.current_rank} → #{o.simulated_rank}
                      </td>
                      <td className="py-1.5 px-2">
                        <StatusBadge status={o.current_status} /> → <StatusBadge status={o.simulated_status} />
                      </td>
                      <td className="py-1.5 px-2">
                        <StatusBadge status={o.current_risk} /> → <StatusBadge status={o.simulated_risk} />
                      </td>
                      <td className="py-1.5 px-2 text-slate-400">
                        {o.shortages.length > 0 ? o.shortages.join(", ") : "Fully covered"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      {/* Allocation Matrix Table */}
      <div className="panel overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-[#1B253B] bg-[#0A101E] text-[11px] uppercase tracking-wider text-slate-400">
                <th className="py-2.5 px-3">Priority</th>
                <th className="py-2.5 px-3">Order & CRD</th>
                <th className="py-2.5 px-3">Material</th>
                <th className="py-2.5 px-3 text-right">Required</th>
                <th className="py-2.5 px-3 text-right">Allocated</th>
                <th className="py-2.5 px-3 text-right">Shortage</th>
                <th className="py-2.5 px-3">Status</th>
                <th className="py-2.5 px-3 text-right">Lock Guard</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1B253B]/70">
              {(rows || []).map((r, idx) => (
                <tr key={`${r.order_number}-${r.material_code}-${idx}`} className="hover:bg-[#121A2E]">
                  <td className="py-2 px-3 font-mono font-bold text-cyan-400">#{r.priority_rank}</td>
                  <td className="py-2 px-3">
                    <div className="font-mono font-semibold text-white">{r.order_number}</div>
                    <div className="text-[10px] text-slate-400">
                      {r.customer_name} • CRD {formatDateShort(r.crd)}
                    </div>
                  </td>
                  <td className="py-2 px-3">
                    <div className="text-slate-200">{r.material_name}</div>
                    <div className="text-[10px] font-mono text-slate-400">{r.material_code}</div>
                  </td>
                  <td className="py-2 px-3 text-right font-mono">
                    {r.required_qty} {r.unit}
                  </td>
                  <td className="py-2 px-3 text-right font-mono text-emerald-400">{r.allocated_qty}</td>
                  <td className="py-2 px-3 text-right font-mono">
                    <span className={r.shortage_qty > 0 ? "text-red-400 font-semibold" : "text-slate-500"}>
                      {r.shortage_qty}
                    </span>
                  </td>
                  <td className="py-2 px-3">
                    <StatusBadge status={r.shortage_qty > 0 ? (r.allocated_qty > 0 ? "PARTIAL" : "SHORTAGE") : "FULL"} />
                  </td>
                  <td className="py-2 px-3 text-right">
                    <button
                      onClick={() => lockMutation.mutate({ orderId: r.order_id, lock: !r.is_locked })}
                      className={`inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] border ${
                        r.is_locked
                          ? "bg-blue-500/15 border-blue-500/40 text-blue-300"
                          : "bg-[#090E1B] border-[#1B253B] text-slate-400 hover:text-white"
                      }`}
                    >
                      {r.is_locked ? <Lock className="h-3 w-3" /> : <Unlock className="h-3 w-3" />}
                      {r.is_locked ? "Locked" : "Lock"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
