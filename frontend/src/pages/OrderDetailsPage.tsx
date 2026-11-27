import React, { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Calendar,
  CheckCircle2,
  Clock,
  Edit3,
  HelpCircle,
  Package,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Truck,
  X,
  XCircle,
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
} from "../components/ui/DesignSystem";

export function OrderDetailsPage() {
  const { orderCode } = useParams<{ orderCode: string }>();
  const { user } = useAuth();
  const qc = useQueryClient();

  const [editOpen, setEditOpen] = useState(false);
  const [cancelOpen, setCancelOpen] = useState(false);
  const [newCrd, setNewCrd] = useState("");
  const [crdReason, setCrdReason] = useState("");
  const [feedback, setFeedback] = useState("");
  const [crdComparisonResult, setCrdComparisonResult] = useState<any | null>(null);

  const { data: order, isLoading } = useQuery({
    queryKey: ["order-detail", orderCode],
    queryFn: () => apiFetch<any>(`/api/orders/${orderCode}`),
    enabled: Boolean(orderCode),
  });

  const canModify = ["INVENTORY_PLANNER", "OPERATIONS_MANAGER", "ADMIN"].includes(user?.role_name || "");

  const extendCrdMut = useMutation({
    mutationFn: (payload: { new_crd_date: string; reason?: string }) =>
      apiFetch<any>(`/api/orders/${orderCode}/extend-crd`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: (res) => {
      setEditOpen(false);
      setCrdComparisonResult(res);
      setFeedback(`CRD extended for ${res.order_code}. Schedule buffer and risk recalculated.`);
      void qc.invalidateQueries();
    },
    onError: (err: any) => setFeedback(`Failed to extend CRD: ${err.message}`),
  });

  const cancelMut = useMutation({
    mutationFn: () =>
      apiFetch<any>(`/api/orders/${orderCode}`, {
        method: "PATCH",
        body: JSON.stringify({ action: "cancel" }),
      }),
    onSuccess: (res) => {
      setCancelOpen(false);
      setFeedback(res.message);
      void qc.invalidateQueries();
    },
    onError: (err: any) => setFeedback(`Failed to cancel order: ${err.message}`),
  });

  if (isLoading || !order) return <LoadingState label="Loading order details..." />;

  const risk = order.delivery_risk || {};

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-24">
      <div className="mb-3">
        <Link to="/orders" className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Customer Orders
        </Link>
      </div>

      <PageHeader
        title={`${order.order_code} — ${order.customer_name}`}
        description={`Customer Tier: ${order.customer_tier} · Priority: ${order.priority_label} · Customer Request Date (CRD): ${order.crd_date}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={order.status} />
            <StatusBadge status={order.allocation_status} />
            <StatusBadge status={risk.risk_level || "ON TRACK"} />
            {canModify && !["Cancelled", "Shipped"].includes(order.status) && (
              <>
                <Button
                  size="sm"
                  variant="primary"
                  onClick={() => {
                    setNewCrd(order.crd_date);
                    setCrdReason("");
                    setEditOpen(true);
                  }}
                  className="bg-blue-600 hover:bg-blue-700 text-white shadow-xs"
                >
                  <Calendar className="h-3.5 w-3.5 mr-1" /> Extend Customer Delivery Date (CRD)
                </Button>
                <Button size="sm" variant="danger" onClick={() => setCancelOpen(true)}>
                  <XCircle className="h-3.5 w-3.5 mr-1" /> Cancel Order
                </Button>
              </>
            )}
          </div>
        }
      />

      {feedback && (
        <div className="rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-xs font-medium text-blue-900 flex items-center justify-between shadow-xs">
          <span>{feedback}</span>
          <button onClick={() => setFeedback("")} className="text-slate-400 hover:text-slate-600">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Before & After Comparison Banner after CRD Extension */}
      {crdComparisonResult && (
        <div className="rounded-2xl border border-blue-200 dark:border-blue-900 bg-blue-50/70 dark:bg-blue-950/40 p-5 shadow-sm space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Sparkles className="h-5 w-5 text-blue-600" />
              <h3 className="text-sm font-bold text-blue-950 dark:text-blue-100">
                CRD Extension Impact Report
              </h3>
            </div>
            <button onClick={() => setCrdComparisonResult(null)} className="text-slate-400 hover:text-slate-600">
              <X className="h-4 w-4" />
            </button>
          </div>

          <p className="text-xs text-blue-900 dark:text-blue-200 leading-relaxed font-medium">
            {crdComparisonResult.impact_message}
          </p>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2 text-xs">
            <div className="rounded-xl bg-white dark:bg-slate-900 p-3.5 border border-slate-200 dark:border-slate-800 space-y-1.5">
              <span className="font-bold uppercase tracking-wider text-[10px] text-slate-400 block">
                BEFORE (Original Schedule)
              </span>
              <div className="flex justify-between">
                <span className="text-slate-500">Promised CRD:</span>
                <strong className="text-slate-900 dark:text-slate-100">{crdComparisonResult.before?.crd_date}</strong>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Projected Ship Date:</span>
                <strong className="text-slate-700 dark:text-slate-300">{crdComparisonResult.before?.projected_ship_date}</strong>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Schedule Buffer:</span>
                <span className="font-semibold text-rose-600">{crdComparisonResult.before?.schedule_buffer_days} days</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Delivery Risk Level:</span>
                <StatusBadge status={crdComparisonResult.before?.risk_level} />
              </div>
            </div>

            <div className="rounded-xl bg-white dark:bg-slate-900 p-3.5 border border-emerald-200 dark:border-emerald-900/60 space-y-1.5">
              <span className="font-bold uppercase tracking-wider text-[10px] text-emerald-600 block">
                AFTER (Updated Schedule)
              </span>
              <div className="flex justify-between">
                <span className="text-slate-500">Extended CRD:</span>
                <strong className="text-blue-600">{crdComparisonResult.after?.crd_date} (+{crdComparisonResult.days_extended}d)</strong>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Projected Ship Date:</span>
                <strong className="text-slate-700 dark:text-slate-300">{crdComparisonResult.after?.projected_ship_date}</strong>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Schedule Buffer:</span>
                <span className={`font-bold ${crdComparisonResult.after?.schedule_buffer_days >= 0 ? "text-emerald-600" : "text-rose-600"}`}>
                  {crdComparisonResult.after?.schedule_buffer_days >= 0 ? `+${crdComparisonResult.after?.schedule_buffer_days}d early` : `${crdComparisonResult.after?.schedule_buffer_days}d late`}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Delivery Risk Level:</span>
                <StatusBadge status={crdComparisonResult.after?.risk_level} />
              </div>
            </div>
          </div>

          {crdComparisonResult.has_unfulfilled_material && (
            <div className="pt-2 flex items-center justify-between text-xs text-amber-800 bg-amber-50 p-2.5 rounded-lg border border-amber-200">
              <span className="flex items-center gap-1.5">
                <AlertTriangle className="h-4 w-4 text-amber-600" />
                Note: Extending the delivery date does not create materials. A material shortage still requires procurement.
              </span>
              <Link to="/recommendations" className="font-bold text-blue-600 hover:underline">
                Create PO Proposal →
              </Link>
            </div>
          )}
        </div>
      )}

      {/* Delivery Risk Assessment Card */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card title="Delivery Risk Assessment" className="lg:col-span-2" subtitle={`Model Mode: ${risk.model_mode || "Rule-based & ML"}`}>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
            <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-3 text-xs border border-slate-100 dark:border-slate-800">
              <div className="text-slate-500">Days Until Deadline</div>
              <div className="mt-1 text-lg font-bold text-slate-900 dark:text-slate-100">{risk.days_remaining_until_crd} days</div>
            </div>
            <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-3 text-xs border border-slate-100 dark:border-slate-800">
              <div className="text-slate-500">Estimated Ready Date</div>
              <div className="mt-1 text-lg font-bold text-slate-900 dark:text-slate-100">{risk.projected_ship_date}</div>
            </div>
            <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-3 text-xs border border-slate-100 dark:border-slate-800">
              <div className="text-slate-500">Schedule Buffer</div>
              <div className={`mt-1 text-lg font-bold ${risk.days_early_or_late < 0 ? "text-rose-600" : "text-emerald-600"}`}>
                {risk.days_early_or_late >= 0 ? `+${risk.days_early_or_late}d early` : `${risk.days_early_or_late}d late`}
              </div>
            </div>
            <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-3 text-xs border border-slate-100 dark:border-slate-800">
              <div className="text-slate-500">Delay Probability</div>
              <div className="mt-1 text-lg font-bold text-slate-900 dark:text-slate-100">
                {risk.risk_probability !== null && risk.risk_probability !== undefined ? `${Math.round(risk.risk_probability * 100)}%` : "Rule-based"}
              </div>
            </div>
          </div>

          <div className="space-y-3 text-xs">
            <div>
              <div className="font-semibold text-slate-800 dark:text-slate-200 mb-1">Identified Risk Factors:</div>
              <ul className="list-disc pl-5 space-y-1 text-slate-600 dark:text-slate-300">
                {(risk.main_risk_factors || []).map((f: string, i: number) => (
                  <li key={i}>{f}</li>
                ))}
              </ul>
            </div>

            <div className="pt-2 border-t border-slate-100 dark:border-slate-800">
              <div className="font-semibold text-slate-800 dark:text-slate-200 mb-1">Recommended Solution:</div>
              <p className="text-slate-600 dark:text-slate-300 leading-relaxed">{risk.recommended_mitigation}</p>
            </div>
          </div>
        </Card>

        {/* Order Details & Summary Card */}
        <Card title="Order Schedule Timeline" subtitle="From placement to promised delivery">
          <div className="space-y-3 text-xs">
            <div className="flex justify-between items-center py-1.5 border-b border-slate-100 dark:border-slate-800">
              <span className="text-slate-500">Order Code:</span>
              <strong className="text-slate-900 dark:text-slate-100 font-mono">{order.order_code}</strong>
            </div>
            <div className="flex justify-between items-center py-1.5 border-b border-slate-100 dark:border-slate-800">
              <span className="text-slate-500">Customer:</span>
              <strong className="text-slate-900 dark:text-slate-100">{order.customer_name}</strong>
            </div>
            <div className="flex justify-between items-center py-1.5 border-b border-slate-100 dark:border-slate-800">
              <span className="text-slate-500">Customer Tier:</span>
              <span className="font-semibold text-blue-600">{order.customer_tier}</span>
            </div>
            <div className="flex justify-between items-center py-1.5 border-b border-slate-100 dark:border-slate-800">
              <span className="text-slate-500">Production Duration:</span>
              <span className="text-slate-800 dark:text-slate-200">{order.production_duration_days} days</span>
            </div>
            <div className="flex justify-between items-center py-1.5 border-b border-slate-100 dark:border-slate-800">
              <span className="text-slate-500">Shipping Lead Time:</span>
              <span className="text-slate-800 dark:text-slate-200">{order.shipping_lead_days} days</span>
            </div>
            <div className="flex justify-between items-center py-1.5">
              <span className="text-slate-500">Promised CRD:</span>
              <strong className="text-slate-900 dark:text-slate-100">{order.crd_date}</strong>
            </div>
          </div>
        </Card>
      </div>

      {/* Bill of Materials Requirements Table */}
      <Card title="Bill of Materials & Inventory Allocation" subtitle="Materials required to manufacture this customer order">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 dark:bg-slate-800 text-slate-500 border-b border-slate-200 dark:border-slate-700">
              <tr>
                <th className="py-2.5 px-3">Material</th>
                <th className="py-2.5 px-3 text-right">Required</th>
                <th className="py-2.5 px-3 text-right">Allocated</th>
                <th className="py-2.5 px-3 text-right">Shortage</th>
                <th className="py-2.5 px-3">Status</th>
                <th className="py-2.5 px-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {(order.requirements || []).map((req: any, i: number) => {
                const unfulfilled = Math.max(0, req.required_qty - req.allocated_qty);
                const isFullyAllocated = unfulfilled === 0;

                return (
                  <tr key={i} className="hover:bg-slate-50/50 dark:hover:bg-slate-800/40">
                    <td className="py-2.5 px-3">
                      <Link to={`/inventory/${req.material_code}`} className="font-semibold text-blue-600 hover:underline">
                        {req.material_code}
                      </Link>
                      <span className="text-slate-500 block text-[11px]">{req.material_name}</span>
                    </td>
                    <td className="py-2.5 px-3 text-right font-medium">{req.required_qty} {req.unit}</td>
                    <td className="py-2.5 px-3 text-right font-semibold text-slate-800 dark:text-slate-200">{req.allocated_qty} {req.unit}</td>
                    <td className="py-2.5 px-3 text-right font-bold">
                      <span className={unfulfilled > 0 ? "text-rose-600" : "text-emerald-600"}>
                        {unfulfilled > 0 ? `${unfulfilled} ${req.unit}` : "None"}
                      </span>
                    </td>
                    <td className="py-2.5 px-3">
                      <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${isFullyAllocated ? "bg-emerald-100 text-emerald-800" : "bg-rose-100 text-rose-800"}`}>
                        {isFullyAllocated ? "Satisfied" : "Shortage"}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 text-right">
                      {unfulfilled > 0 && (
                        <Link
                          to="/recommendations"
                          className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 hover:underline"
                        >
                          Buy Material <ArrowRight className="h-3 w-3" />
                        </Link>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>

      {/* EXTEND CRD MODAL */}
      <ConfirmModal
        open={editOpen}
        title={`Extend Delivery Date (CRD) — ${order.order_code}`}
        description="Select a new customer delivery deadline. Delivery risk and schedule feasibility will be recalculated instantly."
        confirmLabel="Extend CRD & Recalculate"
        loading={extendCrdMut.isPending}
        onConfirm={() => extendCrdMut.mutate({ new_crd_date: newCrd, reason: crdReason })}
        onClose={() => setEditOpen(false)}
      >
        <div className="space-y-3 text-xs">
          <div>
            <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">
              Current Customer Request Date: <strong className="text-slate-900 dark:text-slate-100">{order.crd_date}</strong>
            </label>
          </div>
          <div>
            <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">
              New Customer Request Date (CRD)
            </label>
            <input
              type="date"
              value={newCrd}
              onChange={(e) => setNewCrd(e.target.value)}
              className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm font-semibold"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">
              Reason / Customer Agreement Note:
            </label>
            <textarea
              rows={2}
              value={crdReason}
              onChange={(e) => setCrdReason(e.target.value)}
              placeholder="e.g. Customer approved 5-day delivery extension due to assembly design changes."
              className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 p-2 text-xs"
            />
          </div>
        </div>
      </ConfirmModal>

      {/* CANCEL ORDER MODAL */}
      <ConfirmModal
        open={cancelOpen}
        title={`Cancel Order ${order.order_code}`}
        description="Cancelling this order will release all currently allocated materials back to warehouse inventory for other customer orders."
        confirmLabel="Cancel Order & Release Stock"
        variant="danger"
        loading={cancelMut.isPending}
        onConfirm={() => cancelMut.mutate()}
        onClose={() => setCancelOpen(false)}
      />
    </div>
  );
}
