import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Search, WifiOff } from "lucide-react";
import { ErrorState, LoadingState, PageHeader, StatusBadge } from "../components/ui";
import { apiRequest, formatDateShort, formatDateTimeShort, formatINR } from "../services/api";
import { MaterialSnapshot } from "../types";

export const InventoryPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [txType, setTxType] = useState<"RECEIVE" | "CONSUME" | "ADJUST">("RECEIVE");
  const [qty, setQty] = useState("50");
  const [notes, setNotes] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);

  const { data: materials, isLoading, error, refetch } = useQuery({
    queryKey: ["inventory-materials"],
    queryFn: () => apiRequest<MaterialSnapshot[]>("/inventory/materials"),
  });

  const { data: detail } = useQuery({
    queryKey: ["inventory-detail", selectedId],
    queryFn: () => apiRequest<MaterialSnapshot>(`/inventory/materials/${selectedId}`),
    enabled: selectedId !== null,
  });

  const adjustMutation = useMutation({
    mutationFn: (payload: { material_id: number; tx_type: string; quantity: number; notes: string }) =>
      apiRequest("/inventory/adjust", { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: () => {
      setFeedback("Inventory updated and downstream allocations recalculated.");
      setNotes("");
      queryClient.invalidateQueries();
      setTimeout(() => setFeedback(null), 4000);
    },
    onError: (err: Error) => {
      setFeedback(`Error: ${err.message}`);
    },
  });

  if (isLoading) return <LoadingState label="Calculating net availability across warehouses..." />;
  if (error) return <ErrorState message={(error as Error).message} onRetry={() => refetch()} />;

  const filtered = (materials || []).filter((m) => {
    const matchesSearch =
      m.name.toLowerCase().includes(search.toLowerCase()) ||
      m.sku.toLowerCase().includes(search.toLowerCase()) ||
      m.material_code.toLowerCase().includes(search.toLowerCase());
    const matchesStatus = statusFilter === "ALL" || m.stock_status === statusFilter;
    return matchesSearch && matchesStatus;
  });

  return (
    <div className="space-y-5">
      <PageHeader
        title="Inventory Intelligence Engine"
        subtitle="NET AVAILABILITY = ON-HAND + CONFIRMED INCOMING - ALLOCATED (cancelled shipments excluded)"
      />

      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px] max-w-sm">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            placeholder="Search material, SKU or code..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full pl-9 pr-3 py-2 rounded-lg bg-[#0D1322] border border-[#1B253B] text-xs text-white focus:outline-none focus:border-blue-500"
          />
        </div>
        <div className="flex gap-1.5">
          {["ALL", "HEALTHY", "LOW", "CRITICAL", "OUT_OF_STOCK"].map((st) => (
            <button
              key={st}
              onClick={() => setStatusFilter(st)}
              className={`px-2.5 py-1.5 rounded-lg text-xs font-medium border ${
                statusFilter === st
                  ? "bg-blue-600/20 border-blue-500 text-blue-300"
                  : "bg-[#0D1322] border-[#1B253B] text-slate-400 hover:text-slate-200"
              }`}
            >
              {st.replace(/_/g, " ")}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <div className={`panel overflow-hidden ${selectedId ? "xl:col-span-2" : "xl:col-span-3"}`}>
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-[#1B253B] bg-[#0A101E] text-[11px] uppercase tracking-wider text-slate-400">
                  <th className="py-2.5 px-3">Material</th>
                  <th className="py-2.5 px-3 text-right">On-Hand</th>
                  <th className="py-2.5 px-3 text-right">Allocated</th>
                  <th className="py-2.5 px-3 text-right">Incoming</th>
                  <th className="py-2.5 px-3 text-right">Net Avail</th>
                  <th className="py-2.5 px-3 text-right">Safety</th>
                  <th className="py-2.5 px-3 text-right">Days Left</th>
                  <th className="py-2.5 px-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1B253B]/70">
                {filtered.map((m) => (
                  <tr
                    key={m.id}
                    onClick={() => setSelectedId(m.id)}
                    className={`cursor-pointer transition-colors ${
                      selectedId === m.id ? "bg-blue-500/10" : "hover:bg-[#121A2E]"
                    }`}
                  >
                    <td className="py-2.5 px-3">
                      <div className="font-medium text-white flex items-center gap-1.5">
                        {m.name}
                        {m.is_feed_stale && (
                          <span title={`Feed stale (${m.feed_age_minutes}m old)`} className="text-amber-400">
                            <WifiOff className="h-3.5 w-3.5" />
                          </span>
                        )}
                      </div>
                      <div className="text-[11px] font-mono text-slate-400">
                        {m.material_code} • {m.sku} • {m.warehouse_name}
                      </div>
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono tabular-nums">
                      {m.on_hand_qty.toLocaleString()} {m.unit}
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono tabular-nums text-blue-300">
                      {m.allocated_qty.toLocaleString()}
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono tabular-nums text-cyan-400">
                      +{m.confirmed_incoming_qty.toLocaleString()}
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono tabular-nums font-semibold text-white">
                      {m.net_availability_qty.toLocaleString()}
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono tabular-nums text-slate-400">
                      {m.safety_stock.toLocaleString()}
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono tabular-nums">
                      {m.days_of_inventory_remaining >= 900 ? "∞" : `${m.days_of_inventory_remaining}d`}
                    </td>
                    <td className="py-2.5 px-3">
                      <StatusBadge status={m.stock_status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Material Detail + Transaction Timeline */}
        {selectedId && detail && (
          <div className="panel p-4 space-y-4">
            <div className="flex items-start justify-between gap-2 border-b border-[#1B253B] pb-3">
              <div>
                <div className="text-[11px] font-mono text-cyan-400">{detail.material_code} • {detail.sku}</div>
                <h3 className="text-sm font-semibold text-white mt-0.5">{detail.name}</h3>
                <div className="text-[11px] text-slate-400 mt-0.5">
                  Supplier: {detail.supplier_name} • Cost: {formatINR(detail.unit_cost)}/{detail.unit}
                </div>
              </div>
              <button onClick={() => setSelectedId(null)} className="text-xs text-slate-400 hover:text-white">
                Close
              </button>
            </div>

            {detail.is_feed_stale && (
              <div className="p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/30 text-xs text-amber-300 flex items-start gap-2">
                <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                <span>
                  Stale Feed Warning: Last telemetry update was {detail.feed_age_minutes}m ago (threshold:{" "}
                  {detail.freshness_threshold_minutes}m). Separate from stock shortage.
                </span>
              </div>
            )}

            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="p-2.5 rounded bg-[#090E1B] border border-[#1B253B]">
                <div className="text-slate-400 text-[10px]">Physical Available</div>
                <div className="font-mono font-bold text-white text-sm">
                  {detail.physical_available_qty} {detail.unit}
                </div>
              </div>
              <div className="p-2.5 rounded bg-[#090E1B] border border-[#1B253B]">
                <div className="text-slate-400 text-[10px]">Projected Stock-Out</div>
                <div className="font-mono font-bold text-amber-400 text-sm">
                  {formatDateShort(detail.projected_stock_out_date)}
                </div>
              </div>
            </div>

            {/* Adjustment Form */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                adjustMutation.mutate({
                  material_id: detail.id,
                  tx_type: txType,
                  quantity: Number(qty),
                  notes,
                });
              }}
              className="p-3 rounded-lg bg-[#090E1B] border border-[#1B253B] space-y-2.5"
            >
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-300">
                Record Inventory Transaction
              </div>
              <div className="grid grid-cols-2 gap-2">
                <select
                  value={txType}
                  onChange={(e) => setTxType(e.target.value as any)}
                  className="px-2 py-1.5 rounded bg-[#0D1322] border border-[#1E2B45] text-xs text-white"
                >
                  <option value="RECEIVE">RECEIVE (+)</option>
                  <option value="CONSUME">CONSUME (-)</option>
                  <option value="ADJUST">ADJUST (+/-)</option>
                </select>
                <input
                  type="number"
                  step="any"
                  value={qty}
                  onChange={(e) => setQty(e.target.value)}
                  required
                  className="px-2 py-1.5 rounded bg-[#0D1322] border border-[#1E2B45] text-xs text-white font-mono"
                />
              </div>
              <input
                type="text"
                placeholder="Audit reason / batch reference..."
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                className="w-full px-2 py-1.5 rounded bg-[#0D1322] border border-[#1E2B45] text-xs text-white"
              />
              {feedback && <div className="text-[11px] text-cyan-400">{feedback}</div>}
              <button
                type="submit"
                disabled={adjustMutation.isPending}
                className="w-full py-1.5 rounded bg-blue-600 hover:bg-blue-500 text-xs font-medium text-white disabled:opacity-50"
              >
                {adjustMutation.isPending ? "Applying..." : "Apply Transaction"}
              </button>
            </form>

            {/* Transaction Timeline */}
            <div>
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-2">
                Recent Transaction Timeline
              </div>
              <div className="space-y-1.5 max-h-56 overflow-y-auto pr-1">
                {(detail.transactions || []).slice(0, 12).map((tx) => (
                  <div key={tx.id} className="p-2 rounded bg-[#090E1B] border border-[#1B253B] text-[11px] flex justify-between gap-2">
                    <div>
                      <span className="font-mono font-semibold text-slate-200">{tx.tx_type}</span>{" "}
                      <span className={tx.quantity >= 0 ? "text-emerald-400 font-mono" : "text-amber-400 font-mono"}>
                        {tx.quantity >= 0 ? `+${tx.quantity}` : tx.quantity}
                      </span>
                      <div className="text-slate-500">{tx.notes || tx.reference_id}</div>
                    </div>
                    <div className="text-right text-slate-400 font-mono shrink-0">
                      <div>Bal: {tx.balance_after}</div>
                      <div className="text-[10px]">{formatDateTimeShort(tx.created_at)}</div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
