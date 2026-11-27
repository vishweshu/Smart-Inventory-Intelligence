import React, { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search, Trash2 } from "lucide-react";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";
import {
  Button,
  Card,
  ConfirmModal,
  InfoTooltip,
  LoadingState,
  PageHeader,
  StatusBadge,
} from "../components/ui/DesignSystem";
import type { CustomerOrderItem, MaterialItem } from "../types";

export function OrdersPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("ALL");
  const [risk, setRisk] = useState("ALL");
  const [createOpen, setCreateOpen] = useState(false);
  const [customerName, setCustomerName] = useState("Apex Manufacturing");
  const [customerTier, setCustomerTier] = useState("ENTERPRISE");
  const [priorityLabel, setPriorityLabel] = useState("HIGH");
  const [crdDate, setCrdDate] = useState(() => {
    const d = new Date();
    d.setDate(d.getDate() + 6);
    return d.toISOString().slice(0, 10);
  });
  const [reqLines, setReqLines] = useState<Array<{ material_code: string; required_qty: number }>>([
    { material_code: "RM-102", required_qty: 60 },
  ]);
  const [feedback, setFeedback] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  const { data: orders, isLoading } = useQuery({
    queryKey: ["orders", search, status, risk],
    queryFn: () =>
      apiFetch<CustomerOrderItem[]>(
        `/api/orders?search=${encodeURIComponent(search)}&status=${encodeURIComponent(status)}&risk=${encodeURIComponent(risk)}`
      ),
  });

  const { data: invData } = useQuery({
    queryKey: ["inventory-options"],
    queryFn: () => apiFetch<{ items: MaterialItem[] }>("/api/inventory"),
  });

  const canCreate = ["INVENTORY_PLANNER", "OPERATIONS_MANAGER", "ADMIN"].includes(user?.role_name || "");

  const createMut = useMutation({
    mutationFn: () =>
      apiFetch<any>("/api/orders", {
        method: "POST",
        body: JSON.stringify({
          customer_name: customerName,
          customer_tier: customerTier,
          priority_label: priorityLabel,
          crd_date: crdDate,
          requirements: reqLines,
        }),
      }),
    onSuccess: (res) => {
      setCreateOpen(false);
      setErrorMsg("");
      setFeedback(`Created customer order ${res.order_code}. Delivery risk recalculated — visit Allocation Planner to allocate materials.`);
      void qc.invalidateQueries();
    },
    onError: (err: any) => setErrorMsg(err.message || "Failed to create order."),
  });

  if (isLoading) return <LoadingState label="Loading customer orders..." />;

  return (
    <div>
      <PageHeader
        title="Customer Orders"
        description="Outbound customer demand: create orders, track Customer Request Dates (CRDs), allocation coverage, and delivery risk."
        demoBanner
        actions={
          canCreate && (
            <Button size="sm" onClick={() => setCreateOpen(true)}>
              <Plus className="h-4 w-4" /> Create Customer Order
            </Button>
          )
        }
      />

      {feedback && (
        <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-[#16A34A] flex items-center justify-between">
          <span>{feedback}</span>
          <Link to="/allocation-planner" className="underline font-semibold">Open Allocation Planner →</Link>
        </div>
      )}

      <Card>
        <div className="flex flex-wrap items-center gap-3 mb-4">
          <div className="relative flex-1 min-w-[220px]">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search order ID or customer name..."
              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 pl-9 pr-3 py-2 text-sm focus:border-[#2563EB] focus:outline-none"
            />
          </div>
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
          >
            <option value="ALL">All Statuses</option>
            <option value="Pending Allocation">Pending Allocation</option>
            <option value="Allocated">Allocated</option>
            <option value="In Production">In Production</option>
            <option value="Ready to Ship">Ready to Ship</option>
            <option value="Delayed">Delayed</option>
            <option value="Shipped">Shipped</option>
            <option value="Cancelled">Cancelled</option>
          </select>
          <select
            value={risk}
            onChange={(e) => setRisk(e.target.value)}
            className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
          >
            <option value="ALL">All Risk Levels</option>
            <option value="CRITICAL">CRITICAL</option>
            <option value="HIGH RISK">HIGH RISK</option>
            <option value="MEDIUM RISK">MEDIUM RISK</option>
            <option value="LOW RISK">LOW RISK</option>
            <option value="ON TRACK">ON TRACK</option>
          </select>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800 text-xs font-semibold text-slate-500">
                <th className="py-3 pr-4">Order</th>
                <th className="py-3 pr-4">Priority / Tier</th>
                <th className="py-3 pr-4">
                  CRD
                  <InfoTooltip term="Customer Request Date (CRD)" explanation="The promised delivery date requested by the customer." />
                </th>
                <th className="py-3 pr-4">Projected Ship Date</th>
                <th className="py-3 pr-4">Materials</th>
                <th className="py-3 pr-4">Allocation</th>
                <th className="py-3 pr-4">Order Status</th>
                <th className="py-3">Delivery Risk</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {(orders || []).map((o) => (
                <tr key={o.id} className="hover:bg-slate-50/80 dark:hover:bg-slate-800/40">
                  <td className="py-3 pr-4">
                    <Link to={`/orders/${o.order_code}`} className="font-semibold text-[#2563EB] hover:underline">
                      {o.order_code}
                    </Link>
                    <div className="text-xs text-slate-600 dark:text-slate-300">{o.customer_name}</div>
                  </td>
                  <td className="py-3 pr-4 text-xs">
                    <span className="font-semibold">{o.priority_label}</span>
                    <div className="text-slate-400">{o.customer_tier}</div>
                  </td>
                  <td className="py-3 pr-4 text-xs tabular-nums">{o.crd_date}</td>
                  <td className="py-3 pr-4 text-xs tabular-nums">{o.projected_ship_date || "—"}</td>
                  <td className="py-3 pr-4 text-xs">
                    <div className="flex flex-wrap gap-1">
                      {o.requirements.map((r) => (
                        <span
                          key={r.material_code}
                          className="rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 text-[11px]"
                        >
                          {r.material_code}: {r.required_qty}
                          {r.shortage_qty > 0 && <span className="text-[#DC2626] font-semibold"> (-{r.shortage_qty})</span>}
                        </span>
                      ))}
                    </div>
                  </td>
                  <td className="py-3 pr-4"><StatusBadge status={o.allocation_status} /></td>
                  <td className="py-3 pr-4"><StatusBadge status={o.status} /></td>
                  <td className="py-3"><StatusBadge status={o.risk_level} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <ConfirmModal
        open={createOpen}
        title="Create Customer Order"
        description="Creates a new CustomerOrderCreated event, evaluates material requirements, and updates CRD delivery risk."
        confirmLabel="Create Order"
        loading={createMut.isPending}
        onConfirm={() => createMut.mutate()}
        onClose={() => setCreateOpen(false)}
      >
        <div className="space-y-3 text-xs">
          {errorMsg && <div className="text-[#DC2626] font-medium">{errorMsg}</div>}
          <div>
            <label className="block font-medium mb-1">Customer Name</label>
            <input
              value={customerName}
              onChange={(e) => setCustomerName(e.target.value)}
              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
            />
          </div>
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="block font-medium mb-1">Tier</label>
              <select
                value={customerTier}
                onChange={(e) => setCustomerTier(e.target.value)}
                className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-2 text-xs"
              >
                <option value="STRATEGIC">STRATEGIC</option>
                <option value="ENTERPRISE">ENTERPRISE</option>
                <option value="STANDARD">STANDARD</option>
              </select>
            </div>
            <div>
              <label className="block font-medium mb-1">Priority</label>
              <select
                value={priorityLabel}
                onChange={(e) => setPriorityLabel(e.target.value)}
                className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-2 text-xs"
              >
                <option value="CRITICAL">CRITICAL</option>
                <option value="HIGH">HIGH</option>
                <option value="MEDIUM">MEDIUM</option>
                <option value="LOW">LOW</option>
              </select>
            </div>
            <div>
              <label className="block font-medium mb-1">CRD Date</label>
              <input
                type="date"
                value={crdDate}
                onChange={(e) => setCrdDate(e.target.value)}
                className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-2 text-xs"
              />
            </div>
          </div>
          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="font-medium">Required Materials</label>
              <button
                type="button"
                onClick={() => setReqLines((prev) => [...prev, { material_code: invData?.items?.[0]?.material_code || "RM-101", required_qty: 20 }])}
                className="text-[#2563EB] hover:underline font-medium"
              >
                + Add Material
              </button>
            </div>
            <div className="space-y-2 max-h-40 overflow-y-auto">
              {reqLines.map((line, idx) => (
                <div key={idx} className="flex items-center gap-2">
                  <select
                    value={line.material_code}
                    onChange={(e) =>
                      setReqLines((prev) => prev.map((r, i) => (i === idx ? { ...r, material_code: e.target.value } : r)))
                    }
                    className="flex-1 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1.5 text-xs"
                  >
                    {(invData?.items || []).map((m) => (
                      <option key={m.material_code} value={m.material_code}>
                        {m.material_code} — {m.name} (Net: {m.net_availability})
                      </option>
                    ))}
                  </select>
                  <input
                    type="number"
                    min="1"
                    value={line.required_qty}
                    onChange={(e) =>
                      setReqLines((prev) => prev.map((r, i) => (i === idx ? { ...r, required_qty: Number(e.target.value) } : r)))
                    }
                    className="w-20 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1.5 text-xs"
                  />
                  {reqLines.length > 1 && (
                    <button
                      type="button"
                      onClick={() => setReqLines((prev) => prev.filter((_, i) => i !== idx))}
                      className="text-slate-400 hover:text-[#DC2626]"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      </ConfirmModal>
    </div>
  );
}
