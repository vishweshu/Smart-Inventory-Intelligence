import React, { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { FlaskConical, RotateCcw } from "lucide-react";
import { ErrorState, LoadingState, PageHeader, StatusBadge } from "../components/ui";
import { apiRequest, formatDateShort, formatINR } from "../services/api";

export const SimulationPage: React.FC = () => {
  const [materialId, setMaterialId] = useState<string>("");
  const [supplierId, setSupplierId] = useState<string>("");
  const [supplierDelay, setSupplierDelay] = useState(5);
  const [demandPct, setDemandPct] = useState(0);
  const [invReductionPct, setInvReductionPct] = useState(0);
  const [prodDelta, setProdDelta] = useState(0);
  const [addIncoming, setAddIncoming] = useState(0);
  const [purchaseQty, setPurchaseQty] = useState(0);

  const { data: materials } = useQuery({
    queryKey: ["inventory-materials"],
    queryFn: () => apiRequest<any[]>("/inventory/materials"),
  });

  const { data: suppliers } = useQuery({
    queryKey: ["suppliers"],
    queryFn: () => apiRequest<any[]>("/suppliers"),
  });

  const simMutation = useMutation({
    mutationFn: (payload: any) =>
      apiRequest<any>("/simulation/what-if", { method: "POST", body: JSON.stringify(payload) }),
  });

  const runSim = () => {
    simMutation.mutate({
      material_id: materialId ? Number(materialId) : null,
      supplier_id: supplierId ? Number(supplierId) : null,
      supplier_delay_days: supplierDelay,
      demand_increase_pct: demandPct,
      inventory_reduction_pct: invReductionPct,
      production_lead_time_delta_days: prodDelta,
      additional_incoming_qty: addIncoming,
      purchase_qty: purchaseQty,
    });
  };

  const resetAll = () => {
    setMaterialId("");
    setSupplierId("");
    setSupplierDelay(0);
    setDemandPct(0);
    setInvReductionPct(0);
    setProdDelta(0);
    setAddIncoming(0);
    setPurchaseQty(0);
    simMutation.reset();
  };

  if (!materials || !suppliers) return <LoadingState label="Initializing What-If Simulation Lab..." />;

  const res = simMutation.data;

  return (
    <div className="space-y-5">
      <PageHeader
        title="What-If Simulation Lab"
        subtitle="Sandboxed scenario engine — tests supplier delays, demand surges, and procurement options without touching live inventory"
        actions={
          <button
            onClick={resetAll}
            className="px-3 py-1.5 rounded-lg bg-[#111A2E] border border-[#263554] text-xs font-medium text-slate-200 flex items-center gap-1.5"
          >
            <RotateCcw className="h-3.5 w-3.5" /> Reset Scenario
          </button>
        }
      />

      <div className="panel p-4 grid grid-cols-1 md:grid-cols-4 gap-4 text-xs">
        <div>
          <label className="block text-slate-400 mb-1">Target Material (Optional)</label>
          <select
            value={materialId}
            onChange={(e) => setMaterialId(e.target.value)}
            className="w-full px-2.5 py-2 rounded bg-[#090E1B] border border-[#1B253B] text-white"
          >
            <option value="">All Materials</option>
            {materials.map((m) => (
              <option key={m.id} value={m.id}>{m.material_code} — {m.name}</option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-slate-400 mb-1">Target Supplier (Optional)</label>
          <select
            value={supplierId}
            onChange={(e) => setSupplierId(e.target.value)}
            className="w-full px-2.5 py-2 rounded bg-[#090E1B] border border-[#1B253B] text-white"
          >
            <option value="">All Suppliers</option>
            {suppliers.map((s) => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-slate-400 mb-1">Supplier Delivery Delay: <strong className="text-amber-400 font-mono">+{supplierDelay} days</strong></label>
          <input type="range" min="0" max="15" value={supplierDelay} onChange={(e) => setSupplierDelay(Number(e.target.value))} className="w-full accent-cyan-400" />
        </div>

        <div>
          <label className="block text-slate-400 mb-1">Demand Surge: <strong className="text-amber-400 font-mono">+{demandPct}%</strong></label>
          <input type="range" min="0" max="100" step="5" value={demandPct} onChange={(e) => setDemandPct(Number(e.target.value))} className="w-full accent-cyan-400" />
        </div>

        <div>
          <label className="block text-slate-400 mb-1">Inventory Shrinkage: <strong className="text-red-400 font-mono">-{invReductionPct}%</strong></label>
          <input type="range" min="0" max="80" step="5" value={invReductionPct} onChange={(e) => setInvReductionPct(Number(e.target.value))} className="w-full accent-red-400" />
        </div>

        <div>
          <label className="block text-slate-400 mb-1">Prod. Lead Time Delta: <strong className="text-cyan-400 font-mono">{prodDelta >= 0 ? `+${prodDelta}` : prodDelta}d</strong></label>
          <input type="range" min="-2" max="7" value={prodDelta} onChange={(e) => setProdDelta(Number(e.target.value))} className="w-full accent-blue-400" />
        </div>

        <div>
          <label className="block text-slate-400 mb-1">Emergency Incoming Stock (units)</label>
          <input type="number" min="0" value={addIncoming} onChange={(e) => setAddIncoming(Number(e.target.value))} className="w-full px-2.5 py-1.5 rounded bg-[#090E1B] border border-[#1B253B] text-white font-mono" />
        </div>

        <div className="flex items-end">
          <button
            onClick={runSim}
            disabled={simMutation.isPending}
            className="w-full py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold flex items-center justify-center gap-1.5"
          >
            <FlaskConical className="h-4 w-4" />
            {simMutation.isPending ? "Simulating..." : "Run What-If Simulation"}
          </button>
        </div>
      </div>

      {simMutation.error && <ErrorState message={(simMutation.error as Error).message} />}

      {res && (
        <div className="space-y-4">
          {/* Summary Before vs After */}
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
            <div className="panel p-3.5">
              <div className="text-[11px] text-slate-400">Orders at Risk (Before → After)</div>
              <div className="text-lg font-mono font-bold text-white mt-1">
                {res.summary.orders_at_risk_before} →{" "}
                <span className={res.summary.orders_at_risk_after > res.summary.orders_at_risk_before ? "text-red-400" : "text-emerald-400"}>
                  {res.summary.orders_at_risk_after}
                </span>
              </div>
            </div>
            <div className="panel p-3.5">
              <div className="text-[11px] text-slate-400">Late Deliveries (Before → After)</div>
              <div className="text-lg font-mono font-bold text-white mt-1">
                {res.summary.late_orders_before} →{" "}
                <span className={res.summary.late_orders_after > res.summary.late_orders_before ? "text-red-400" : "text-emerald-400"}>
                  {res.summary.late_orders_after}
                </span>
              </div>
            </div>
            <div className="panel p-3.5">
              <div className="text-[11px] text-slate-400">Revenue Exposed Before</div>
              <div className="text-lg font-mono font-bold text-amber-400 mt-1">
                {formatINR(res.summary.revenue_at_risk_before_inr)}
              </div>
            </div>
            <div className="panel p-3.5">
              <div className="text-[11px] text-slate-400">Revenue Exposed After</div>
              <div className="text-lg font-mono font-bold text-red-400 mt-1">
                {formatINR(res.summary.revenue_at_risk_after_inr)}
              </div>
            </div>
          </div>

          {/* Order Before vs After Table */}
          <div className="panel overflow-hidden">
            <div className="p-3 border-b border-[#1B253B] text-xs font-semibold text-slate-300">
              Customer Order Impact Analysis
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="border-b border-[#1B253B] bg-[#0A101E] text-[11px] uppercase text-slate-400">
                    <th className="py-2 px-3">Order</th>
                    <th className="py-2 px-3">CRD</th>
                    <th className="py-2 px-3">Ship Date (Before → After)</th>
                    <th className="py-2 px-3">Delay (Before → After)</th>
                    <th className="py-2 px-3">Risk (Before → After)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1B253B]/70">
                  {res.orders.map((o: any) => (
                    <tr key={o.order_number} className={o.impact_changed ? "bg-amber-500/5" : ""}>
                      <td className="py-2 px-3 font-mono text-white">
                        {o.order_number} <span className="text-slate-400 font-sans">({o.customer_name})</span>
                      </td>
                      <td className="py-2 px-3 font-mono text-slate-300">{formatDateShort(o.crd)}</td>
                      <td className="py-2 px-3 font-mono text-slate-200">
                        {formatDateShort(o.before_ship_date)} →{" "}
                        <span className={o.after_delay_days > o.before_delay_days ? "text-red-400 font-bold" : "text-cyan-300"}>
                          {formatDateShort(o.after_ship_date)}
                        </span>
                      </td>
                      <td className="py-2 px-3 font-mono">
                        +{o.before_delay_days}d →{" "}
                        <span className={o.after_delay_days > o.before_delay_days ? "text-red-400 font-bold" : "text-slate-300"}>
                          +{o.after_delay_days}d
                        </span>
                      </td>
                      <td className="py-2 px-3">
                        <StatusBadge status={o.before_risk} /> → <StatusBadge status={o.after_risk} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
