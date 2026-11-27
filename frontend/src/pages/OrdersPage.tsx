import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, ShieldAlert } from "lucide-react";
import { ErrorState, LoadingState, PageHeader, StatusBadge } from "../components/ui";
import { useAuth } from "../contexts/AuthContext";
import { apiRequest, formatDateShort, formatINR } from "../services/api";
import { CustomerOrderItem } from "../types";

export const OrdersPage: React.FC = () => {
  const { hasRole, user } = useAuth();
  const canCreateOrder = hasRole("OPERATIONS_MANAGER", "ADMINISTRATOR");
  const queryClient = useQueryClient();
  const [selectedOrder, setSelectedOrder] = useState<CustomerOrderItem | null>(null);
  const [riskFilter, setRiskFilter] = useState("ALL");
  const [showCreate, setShowCreate] = useState(false);
  const [customerId, setCustomerId] = useState("1");
  const [productId, setProductId] = useState("1");
  const [quantity, setQuantity] = useState("15");
  const [crdDays, setCrdDays] = useState("4");
  const [createErr, setCreateErr] = useState<string | null>(null);

  const { data: orders, isLoading, error, refetch } = useQuery({
    queryKey: ["orders"],
    queryFn: () => apiRequest<CustomerOrderItem[]>("/orders"),
  });

  const { data: meta } = useQuery({
    queryKey: ["orders-meta"],
    queryFn: () => apiRequest<{ customers: any[]; products: any[] }>("/orders/meta"),
  });

  const createOrderMutation = useMutation({
    mutationFn: (payload: any) => apiRequest<CustomerOrderItem>("/orders/create", { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: (created) => {
      setShowCreate(false);
      setCreateErr(null);
      setSelectedOrder(created);
      queryClient.invalidateQueries();
    },
    onError: (err: Error) => setCreateErr(err.message),
  });

  if (isLoading) return <LoadingState label="Evaluating CRD delivery risks across open orders..." />;
  if (error) return <ErrorState message={(error as Error).message} onRetry={() => refetch()} />;

  const filtered = (orders || []).filter((o) => riskFilter === "ALL" || o.risk_level === riskFilter);
  const activeOrder = selectedOrder
    ? (orders || []).find((o) => o.id === selectedOrder.id) || selectedOrder
    : filtered[0] || null;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Customer Orders"
        subtitle="Track order due dates (CRD), projected ship dates, and why any order is at risk"
        actions={
          <button
            onClick={() => canCreateOrder && setShowCreate(!showCreate)}
            disabled={!canCreateOrder}
            title={
              canCreateOrder
                ? "Create a new customer order"
                : `Your current role (${user?.role}) is read-only for orders. Sign in as Operations Manager or Admin to create orders.`
            }
            className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-45 disabled:cursor-not-allowed text-xs font-medium text-white flex items-center gap-1.5"
          >
            <Plus className="h-3.5 w-3.5" /> Create Customer Order
          </button>
        }
      />

      {!canCreateOrder && (
        <div className="panel p-3 border-amber-500/30 bg-amber-950/10 text-xs text-amber-300">
          Signed in as <strong>{user?.role.replace(/_/g, " ")}</strong> (view-only for customer orders). Sign in as{" "}
          <strong>operations</strong> or <strong>admin</strong> to create new orders.
        </div>
      )}

      {showCreate && meta && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createOrderMutation.mutate({
              customer_id: Number(customerId),
              product_id: Number(productId),
              quantity: Number(quantity),
              crd_days_from_now: Number(crdDays),
            });
          }}
          className="panel p-4 grid grid-cols-1 sm:grid-cols-5 gap-3 items-end"
        >
          <div>
            <label className="block text-[11px] text-slate-400 mb-1">Customer</label>
            <select
              value={customerId}
              onChange={(e) => setCustomerId(e.target.value)}
              className="w-full px-2.5 py-2 rounded bg-[#090E1B] border border-[#1B253B] text-xs text-white"
            >
              {meta.customers.map((c) => (
                <option key={c.id} value={c.id}>{c.name}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[11px] text-slate-400 mb-1">Finished Product</label>
            <select
              value={productId}
              onChange={(e) => setProductId(e.target.value)}
              className="w-full px-2.5 py-2 rounded bg-[#090E1B] border border-[#1B253B] text-xs text-white"
            >
              {meta.products.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[11px] text-slate-400 mb-1">Quantity</label>
            <input
              type="number"
              min="1"
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              className="w-full px-2.5 py-2 rounded bg-[#090E1B] border border-[#1B253B] text-xs text-white font-mono"
            />
          </div>
          <div>
            <label className="block text-[11px] text-slate-400 mb-1">CRD (Days from today)</label>
            <input
              type="number"
              min="1"
              max="60"
              value={crdDays}
              onChange={(e) => setCrdDays(e.target.value)}
              className="w-full px-2.5 py-2 rounded bg-[#090E1B] border border-[#1B253B] text-xs text-white font-mono"
            />
          </div>
          <div className="flex gap-2">
            <button
              type="submit"
              disabled={createOrderMutation.isPending}
              className="flex-1 py-2 rounded bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white"
            >
              {createOrderMutation.isPending ? "Creating..." : "Submit Order"}
            </button>
            <button
              type="button"
              onClick={() => setShowCreate(false)}
              className="px-3 py-2 rounded bg-slate-800 text-xs text-slate-300"
            >
              Cancel
            </button>
          </div>
          {createErr && <div className="sm:col-span-5 text-xs text-red-400">{createErr}</div>}
        </form>
      )}

      <div className="flex flex-wrap gap-1.5">
        {["ALL", "RED", "ORANGE", "YELLOW", "GREEN"].map((lvl) => (
          <button
            key={lvl}
            onClick={() => setRiskFilter(lvl)}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${
              riskFilter === lvl
                ? "bg-blue-600/20 border-blue-500 text-blue-300"
                : "bg-[#0D1322] border-[#1B253B] text-slate-400 hover:text-slate-200"
            }`}
          >
            {lvl}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <div className="panel xl:col-span-2 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-[#1B253B] bg-[#0A101E] text-[11px] uppercase tracking-wider text-slate-400">
                  <th className="py-2.5 px-3">Order</th>
                  <th className="py-2.5 px-3">Product</th>
                  <th className="py-2.5 px-3">CRD</th>
                  <th className="py-2.5 px-3">Projected Ship</th>
                  <th className="py-2.5 px-3 text-right">Delay</th>
                  <th className="py-2.5 px-3">Allocation</th>
                  <th className="py-2.5 px-3">Risk</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1B253B]/70">
                {filtered.map((o) => (
                  <tr
                    key={o.id}
                    onClick={() => setSelectedOrder(o)}
                    className={`cursor-pointer transition-colors ${
                      activeOrder?.id === o.id ? "bg-blue-500/10" : "hover:bg-[#121A2E]"
                    }`}
                  >
                    <td className="py-2.5 px-3">
                      <div className="font-mono font-semibold text-white">{o.order_number}</div>
                      <div className="text-[11px] text-slate-400">{o.customer_name}</div>
                    </td>
                    <td className="py-2.5 px-3">
                      <div className="text-slate-200">{o.items[0]?.product_name}</div>
                      <div className="text-[11px] font-mono text-slate-400">
                        Qty: {o.items[0]?.quantity} • {formatINR(o.total_value)}
                      </div>
                    </td>
                    <td className="py-2.5 px-3 font-mono text-slate-200">{formatDateShort(o.crd)}</td>
                    <td className="py-2.5 px-3 font-mono text-slate-200">{formatDateShort(o.projected_ship_date)}</td>
                    <td className="py-2.5 px-3 text-right font-mono font-semibold">
                      <span className={o.predicted_delay_days > 0 ? "text-red-400" : "text-emerald-400"}>
                        {o.predicted_delay_days > 0 ? `+${o.predicted_delay_days}d` : "0d"}
                      </span>
                    </td>
                    <td className="py-2.5 px-3">
                      <StatusBadge status={o.allocation_status} />
                    </td>
                    <td className="py-2.5 px-3">
                      <div className="flex items-center gap-1.5">
                        <StatusBadge status={o.risk_level} />
                        <span className="font-mono text-[11px] text-slate-400">{o.risk_score}</span>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Explainable Order Risk Inspector */}
        {activeOrder && (
          <div className="panel p-4 space-y-4">
            <div className="flex items-start justify-between border-b border-[#1B253B] pb-3">
              <div>
                <div className="text-[11px] font-mono text-cyan-400">
                  PRIORITY #{activeOrder.priority_rank} • {activeOrder.customer_name}
                </div>
                <h3 className="text-base font-bold font-mono text-white mt-0.5">{activeOrder.order_number}</h3>
              </div>
              <StatusBadge status={activeOrder.risk_level} />
            </div>

            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="p-2.5 rounded bg-[#090E1B] border border-[#1B253B]">
                <div className="text-[10px] text-slate-400">Customer Request Date</div>
                <div className="font-mono font-semibold text-white mt-0.5">{formatDateShort(activeOrder.crd)}</div>
              </div>
              <div className="p-2.5 rounded bg-[#090E1B] border border-[#1B253B]">
                <div className="text-[10px] text-slate-400">Projected Ship Date</div>
                <div className={`font-mono font-semibold mt-0.5 ${activeOrder.predicted_delay_days > 0 ? "text-red-400" : "text-emerald-400"}`}>
                  {formatDateShort(activeOrder.projected_ship_date)}
                </div>
              </div>
              <div className="p-2.5 rounded bg-[#090E1B] border border-[#1B253B]">
                <div className="text-[10px] text-slate-400">Material Readiness</div>
                <div className="font-mono text-slate-200 mt-0.5">{formatDateShort(activeOrder.material_readiness_date)}</div>
              </div>
              <div className="p-2.5 rounded bg-[#090E1B] border border-[#1B253B]">
                <div className="text-[10px] text-slate-400">Expected Delay</div>
                <div className={`font-mono font-bold mt-0.5 ${activeOrder.predicted_delay_days > 0 ? "text-red-400" : "text-emerald-400"}`}>
                  {activeOrder.predicted_delay_days} Days
                </div>
              </div>
            </div>

            <div className="p-3 rounded-lg bg-[#090E1B] border border-[#1B253B] space-y-2">
              <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-amber-400">
                <ShieldAlert className="h-3.5 w-3.5" />
                <span>Explainable Risk Analysis</span>
              </div>
              <p className="text-xs text-slate-200 leading-relaxed">{activeOrder.risk_explanation}</p>
              <div className="pt-2 border-t border-[#1B253B]">
                <div className="text-[10px] uppercase tracking-wider text-cyan-400 font-semibold">
                  Recommended Action
                </div>
                <p className="text-xs text-cyan-200 mt-0.5">{activeOrder.recommended_action}</p>
              </div>
            </div>

            <div>
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-2">
                BOM Material Allocation Breakdown
              </div>
              <div className="space-y-1.5">
                {activeOrder.requirements.map((r) => (
                  <div key={r.material_id} className="p-2 rounded bg-[#090E1B] border border-[#1B253B] text-xs flex justify-between items-center">
                    <div>
                      <div className="text-slate-200 font-medium">{r.material_name}</div>
                      <div className="text-[10px] font-mono text-slate-400">{r.material_code}</div>
                    </div>
                    <div className="text-right font-mono">
                      <div className="text-slate-200">
                        {r.allocated_qty} / {r.required_qty} {r.unit}
                      </div>
                      {r.shortage_qty > 0 ? (
                        <div className="text-[10px] text-red-400">Shortage: {r.shortage_qty} {r.unit}</div>
                      ) : (
                        <div className="text-[10px] text-emerald-400">Allocated</div>
                      )}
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
