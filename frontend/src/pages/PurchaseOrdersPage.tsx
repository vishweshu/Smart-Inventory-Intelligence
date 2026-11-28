import React, { useState } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Clock, MapPin, PackageCheck, Plus, ShieldCheck, Truck, X } from "lucide-react";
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
import { LocationTracker } from "../components/logistics/LocationTracker";

export function PurchaseOrdersPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [tab, setTab] = useState<"proposals" | "pos">("proposals");
  const [decisionTarget, setDecisionTarget] = useState<{ prop: any; decision: "Approved" | "Rejected" } | null>(null);
  const [comment, setComment] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [newMatId, setNewMatId] = useState("");
  const [newQty, setNewQty] = useState("70");
  const [newReason, setNewReason] = useState("");
  const [feedback, setFeedback] = useState("");

  const [receiveModalPo, setReceiveModalPo] = useState<any | null>(null);
  const [receiveQty, setReceiveQty] = useState<number>(0);
  const [trackingPo, setTrackingPo] = useState<string | null>(null);

  const { data: trackingPoData, isLoading: trackingLoading } = useQuery({
    queryKey: ["po-detail-tracking", trackingPo],
    queryFn: () => apiFetch<any>(`/api/purchase-orders/${trackingPo}`),
    enabled: Boolean(trackingPo),
  });

  const { data: proposals, isLoading: pLoading } = useQuery({
    queryKey: ["proposals"],
    queryFn: () => apiFetch<any[]>("/api/proposals"),
  });

  const { data: pos, isLoading: poLoading } = useQuery({
    queryKey: ["purchase-orders"],
    queryFn: () => apiFetch<any[]>("/api/purchase-orders"),
  });

  const { data: inv } = useQuery({
    queryKey: ["inventory-for-po"],
    queryFn: () => apiFetch<any>("/api/inventory"),
  });

  const canApprove = ["PROCUREMENT_MANAGER", "ADMIN"].includes(user?.role_name || "");
  const canCreate = ["INVENTORY_PLANNER", "PROCUREMENT_MANAGER", "ADMIN"].includes(user?.role_name || "");

  const decisionMut = useMutation({
    mutationFn: () =>
      apiFetch<any>(`/api/proposals/${decisionTarget?.prop.id}/decision`, {
        method: "POST",
        body: JSON.stringify({
          decision: decisionTarget?.decision,
          comment,
          confirmed: true,
        }),
      }),
    onSuccess: (res) => {
      setFeedback(`Proposal ${res.proposal_code} marked ${res.status}. ${res.created_po_id ? "Confirmed PO created and added to Incoming Stock!" : ""}`);
      setDecisionTarget(null);
      setComment("");
      void qc.invalidateQueries();
    },
    onError: (err: any) => setFeedback(err.message),
  });

  const createMut = useMutation({
    mutationFn: () =>
      apiFetch<any>("/api/proposals", {
        method: "POST",
        body: JSON.stringify({
          material_id: Number(newMatId || inv?.items?.[0]?.id),
          proposed_qty: Number(newQty),
          reason: newReason || "Manual planner purchase order proposal",
        }),
      }),
    onSuccess: (res) => {
      setCreateOpen(false);
      setFeedback(`Created Proposal ${res.proposal_code} (Pending Approval).`);
      void qc.invalidateQueries();
    },
    onError: (err: any) => setFeedback(err.message),
  });

  const poActionMut = useMutation({
    mutationFn: ({ poNumber, action, delayDays, quantity }: { poNumber: string; action: string; delayDays?: number; quantity?: number }) =>
      apiFetch<any>(`/api/purchase-orders/${poNumber}/action`, {
        method: "POST",
        body: JSON.stringify({ action, delay_days: delayDays, quantity }),
      }),
    onSuccess: (res) => {
      setFeedback(res.message);
      setReceiveModalPo(null);
      void qc.invalidateQueries();
    },
    onError: (err: any) => setFeedback(err.message),
  });

  if (pLoading || poLoading) return <LoadingState label="Loading procurement records..." />;

  return (
    <div>
      <PageHeader
        title="Purchase Orders & Proposals"
        description="End-to-end supplier replenishment workflow: Proposal → Human Approval → Confirmed PO → Dispatch → Delivery Receipt."
        actions={
          canCreate && (
            <Button
              size="sm"
              onClick={() => {
                setNewMatId(String(inv?.items?.[0]?.id || ""));
                setCreateOpen(true);
              }}
            >
              <Plus className="h-4 w-4" /> New Purchase Proposal
            </Button>
          )
        }
      />

      {/* 4-Step Ordering Lifecycle Banner */}
      <Card className="mb-4" title="How Procurement Ordering Works in ClarityStock AI">
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
          <div className="rounded-lg bg-slate-50 dark:bg-slate-800 p-3">
            <div className="font-semibold text-[#172554] dark:text-blue-300">1. Proposal Created</div>
            <p className="mt-1 text-slate-500">Planner or AI Copilot creates a proposal (Pending Approval). Unconfirmed orders never inflate stock.</p>
          </div>
          <div className="rounded-lg bg-slate-50 dark:bg-slate-800 p-3">
            <div className="font-semibold text-[#172554] dark:text-blue-300">2. Human Approval</div>
            <p className="mt-1 text-slate-500">Procurement Manager or Admin approves with explicit confirmation → creates a Confirmed PO.</p>
          </div>
          <div className="rounded-lg bg-slate-50 dark:bg-slate-800 p-3">
            <div className="font-semibold text-[#172554] dark:text-blue-300">3. Dispatched / In Transit</div>
            <p className="mt-1 text-slate-500">Supplier dispatches shipment (or reports a delay), updating Confirmed Incoming &amp; order ETAs.</p>
          </div>
          <div className="rounded-lg bg-slate-50 dark:bg-slate-800 p-3">
            <div className="font-semibold text-[#16A34A]">4. Delivery Received</div>
            <p className="mt-1 text-slate-500">Warehouse receives PO → moves stock from Confirmed Incoming into On-Hand inventory.</p>
          </div>
        </div>
      </Card>

      <div className="mb-4 rounded-xl border border-emerald-200 dark:border-emerald-900 bg-emerald-50/70 dark:bg-emerald-950/30 px-4 py-2.5 text-xs text-slate-700 dark:text-slate-200 flex items-center gap-2">
        <ShieldCheck className="h-4 w-4 text-[#16A34A] shrink-0" />
        <span>
          <strong>Safety Control Active:</strong> Proposals require Procurement Manager or Admin explicit confirmation to become Confirmed POs. Automated supplier emailing is disabled.
        </span>
      </div>

      {feedback && (
        <div className="mb-4 rounded-lg border border-blue-200 bg-blue-50 px-4 py-2.5 text-xs font-medium text-[#172554]">
          {feedback}
        </div>
      )}

      <div className="flex gap-2 mb-4">
        <button
          onClick={() => setTab("proposals")}
          className={`rounded-lg px-4 py-2 text-xs font-semibold ${
            tab === "proposals" ? "bg-[#172554] text-white" : "bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700"
          }`}
        >
          Purchase Order Proposals ({(proposals || []).length})
        </button>
        <button
          onClick={() => setTab("pos")}
          className={`rounded-lg px-4 py-2 text-xs font-semibold ${
            tab === "pos" ? "bg-[#172554] text-white" : "bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700"
          }`}
        >
          Purchase Orders ({(pos || []).length})
        </button>
      </div>

      {tab === "proposals" ? (
        <div className="space-y-3">
          {(proposals || []).map((p) => (
            <Card key={p.id}>
              <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-sm text-[#172554] dark:text-blue-300">{p.proposal_code}</span>
                    <StatusBadge status={p.status} />
                    <span className="text-xs text-slate-500">ETA: {p.expected_delivery_date || "TBD"}</span>
                  </div>
                  <div className="text-sm font-medium">
                    {p.proposed_qty} {p.unit} of{" "}
                    <Link to={`/inventory/${p.material_code}`} className="text-[#2563EB] hover:underline">
                      {p.material_code} ({p.material_name})
                    </Link>{" "}
                    from {p.supplier_name} · Est. ₹{p.estimated_total_cost.toLocaleString("en-IN")}
                  </div>
                  <p className="text-xs text-slate-600 dark:text-slate-300">{p.reason}</p>
                  {p.related_orders?.length > 0 && (
                    <div className="text-[11px] text-slate-500">Related orders: {p.related_orders.join(", ")}</div>
                  )}
                </div>

                {p.status === "Pending Approval" && (
                  <div className="flex items-center gap-2 shrink-0">
                    {canApprove ? (
                      <>
                        <Button size="sm" variant="success" onClick={() => setDecisionTarget({ prop: p, decision: "Approved" })}>
                          <Check className="h-3.5 w-3.5" /> Approve &amp; Create PO
                        </Button>
                        <Button size="sm" variant="danger" onClick={() => setDecisionTarget({ prop: p, decision: "Rejected" })}>
                          <X className="h-3.5 w-3.5" /> Reject
                        </Button>
                      </>
                    ) : (
                      <span className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-2.5 py-1">
                        Switch to Procurement Manager / Admin to approve
                      </span>
                    )}
                  </div>
                )}
              </div>
            </Card>
          ))}
        </div>
      ) : (
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                  <th className="py-2.5 pr-3">PO Number</th>
                  <th className="py-2.5 pr-3">Supplier</th>
                  <th className="py-2.5 pr-3">Items</th>
                  <th className="py-2.5 pr-3">ETA</th>
                  <th className="py-2.5 pr-3 text-right">Total Cost</th>
                  <th className="py-2.5 pr-3">Confirmed</th>
                  <th className="py-2.5 pr-3">Status</th>
                  <th className="py-2.5">Lifecycle Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {(pos || []).map((po) => (
                  <tr key={po.id}>
                    <td className="py-2.5 pr-3">
                      <Link to={`/purchase-orders/${po.po_number}`} className="font-semibold text-[#2563EB] hover:underline">
                        {po.po_number}
                      </Link>
                    </td>
                    <td className="py-2.5 pr-3">{po.supplier_name}</td>
                    <td className="py-2.5 pr-3">
                      {po.items.map((i: any) => `${i.material_code}: ${i.ordered_qty} ${i.unit}`).join(", ")}
                    </td>
                    <td className="py-2.5 pr-3">{po.expected_delivery_date}</td>
                    <td className="py-2.5 pr-3 text-right font-medium">${po.total_cost.toLocaleString("en-US", { minimumFractionDigits: 2 })}</td>
                    <td className="py-2.5 pr-3">{po.is_confirmed ? "Yes" : "No (Draft)"}</td>
                    <td className="py-2.5 pr-3">
                      <StatusBadge status={po.status} />
                      <div className="mt-1 flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => setTrackingPo(po.po_number)}
                          className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#2563EB] hover:underline"
                        >
                          <MapPin className="h-3 w-3" /> Live GPS
                        </button>
                      </div>
                    </td>
                    <td className="py-2.5">
                      <div className="flex flex-wrap gap-1.5">
                        {!po.is_confirmed && canApprove && (
                          <Button size="sm" variant="primary" onClick={() => poActionMut.mutate({ poNumber: po.po_number, action: "confirm" })}>
                            <Check className="h-3 w-3" /> Confirm
                          </Button>
                        )}
                        {po.status === "CONFIRMED" && (
                          <Button size="sm" variant="outline" onClick={() => poActionMut.mutate({ poNumber: po.po_number, action: "dispatch" })}>
                            <Truck className="h-3 w-3" /> Dispatch
                          </Button>
                        )}
                        {["CONFIRMED", "IN_TRANSIT", "DELAYED", "PARTIALLY_RECEIVED"].includes(po.status) && (
                          <>
                            <Button
                              size="sm"
                              variant="success"
                              onClick={() => {
                                setReceiveModalPo(po);
                                const firstItem = po.items?.[0];
                                const rem = firstItem ? Math.max(0, firstItem.ordered_qty - (firstItem.received_qty || 0)) : 0;
                                setReceiveQty(rem);
                              }}
                            >
                              <PackageCheck className="h-3 w-3" /> Receive Goods
                            </Button>
                            <Button size="sm" variant="outline" onClick={() => poActionMut.mutate({ poNumber: po.po_number, action: "delay", delayDays: 3 })}>
                              <Clock className="h-3 w-3" /> +3d Delay
                            </Button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <ConfirmModal
        open={Boolean(decisionTarget)}
        title={`${decisionTarget?.decision} Proposal ${decisionTarget?.prop.proposal_code}`}
        description={
          decisionTarget?.decision === "Approved"
            ? "Confirming approval will create a Confirmed Purchase Order and update confirmed incoming inventory. No automated email is sent to the supplier."
            : "Rejecting this proposal logs the decision in the audit trail without creating any purchase order."
        }
        confirmLabel={`Confirm ${decisionTarget?.decision}`}
        variant={decisionTarget?.decision === "Approved" ? "success" : "danger"}
        loading={decisionMut.isPending}
        onConfirm={() => decisionMut.mutate()}
        onClose={() => setDecisionTarget(null)}
      >
        <textarea
          rows={2}
          value={comment}
          onChange={(e) => setComment(e.target.value)}
          placeholder="Optional approval/rejection note for audit log..."
          className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-xs"
        />
      </ConfirmModal>

      <ConfirmModal
        open={createOpen}
        title="Create Purchase Order Proposal"
        description="Submit a new purchase proposal for Procurement Manager review."
        confirmLabel="Create Proposal"
        loading={createMut.isPending}
        onConfirm={() => createMut.mutate()}
        onClose={() => setCreateOpen(false)}
      >
        <div className="space-y-3 text-xs">
          <div>
            <label className="block font-medium mb-1">Material</label>
            <select
              value={newMatId}
              onChange={(e) => setNewMatId(e.target.value)}
              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
            >
              {(inv?.items || []).map((m: any) => (
                <option key={m.id} value={m.id}>{m.material_code} — {m.name} (Net: {m.net_availability})</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block font-medium mb-1">Proposed Quantity</label>
            <input
              type="number"
              min="1"
              value={newQty}
              onChange={(e) => setNewQty(e.target.value)}
              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block font-medium mb-1">Reason</label>
            <input
              type="text"
              value={newReason}
              onChange={(e) => setNewReason(e.target.value)}
              placeholder="e.g. Cover ORD-1005 shortage + safety stock"
              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
            />
          </div>
        </div>
      </ConfirmModal>
      {/* RECEIVE GOODS MODAL */}
      {receiveModalPo && (
        <ConfirmModal
          open={Boolean(receiveModalPo)}
          title={`Receive Material for ${receiveModalPo.po_number}`}
          description={`Record delivery arrival from ${receiveModalPo.supplier_name}. Physical on-hand inventory will increase, confirmed incoming will decrease, and order allocations will recalculate.`}
          confirmLabel="Confirm Receipt & Update Stock"
          variant="success"
          loading={poActionMut.isPending}
          onConfirm={() =>
            poActionMut.mutate({
              poNumber: receiveModalPo.po_number,
              action: "receive",
              quantity: Number(receiveQty),
            })
          }
          onClose={() => setReceiveModalPo(null)}
        >
          <div className="space-y-3 text-xs">
            <div className="rounded-xl bg-slate-50 dark:bg-slate-800 p-3 border border-slate-200 dark:border-slate-700 space-y-1">
              <span className="font-semibold text-slate-700 dark:text-slate-300 block mb-1">PO Line Items:</span>
              {(receiveModalPo.items || []).map((item: any, idx: number) => {
                const rem = Math.max(0, item.ordered_qty - (item.received_qty || 0));
                return (
                  <div key={idx} className="flex justify-between items-center text-slate-600 dark:text-slate-300">
                    <span>{item.material_code}: {item.ordered_qty} {item.unit} ordered</span>
                    <span>Received: <strong>{item.received_qty || 0}</strong> | Remaining: <strong className="text-blue-600">{rem}</strong></span>
                  </div>
                );
              })}
            </div>

            <div>
              <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Received Quantity in this Delivery:
              </label>
              <input
                type="number"
                min="0.1"
                step="any"
                value={receiveQty}
                onChange={(e) => setReceiveQty(Number(e.target.value))}
                className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm font-semibold text-slate-900 dark:text-slate-100"
              />
              <span className="text-[11px] text-slate-400 mt-1 block">
                Supports partial receipts. Only the quantity received will be moved to physical inventory.
              </span>
            </div>
          </div>
        </ConfirmModal>
      )}

      {/* QUICK LIVE LOCATION TRACKING MODAL */}
      {trackingPo && createPortal(
        <div className="fixed inset-0 z-[9999] flex items-center justify-center bg-slate-900/60 p-4 sm:p-6 backdrop-blur-xs overflow-y-auto">
          <div className="w-full max-w-4xl rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-2xl max-h-[90vh] flex flex-col my-auto animate-scale-in">
            <div className="flex items-center justify-between p-5 border-b border-slate-100 dark:border-slate-800 shrink-0">
              <div>
                <h3 className="text-base font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
                  <MapPin className="h-4 w-4 text-[#2563EB]" />
                  Live Inbound Location Tracking — {trackingPo}
                </h3>
                <p className="text-xs text-slate-500">Real-time GPS telemetry, route checkpoints, and freight status.</p>
              </div>
              <div className="flex items-center gap-3">
                <Link
                  to={`/purchase-orders/${trackingPo}`}
                  className="text-xs text-[#2563EB] font-medium hover:underline"
                >
                  Open Full PO Details →
                </Link>
                <button
                  onClick={() => setTrackingPo(null)}
                  className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-600"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>
            </div>
            <div className="p-5 overflow-y-auto flex-1">
              {trackingLoading ? (
                <LoadingState label="Pinging GPS satellite telemetry..." />
              ) : (
                <LocationTracker
                  tracking={trackingPoData?.tracking}
                  poNumber={trackingPo}
                  onRefresh={() => void qc.invalidateQueries({ queryKey: ["po-detail-tracking", trackingPo] })}
                />
              )}
            </div>
          </div>
        </div>,
        document.body
      )}
    </div>
  );
}
