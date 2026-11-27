import React, { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, PackagePlus, PlusCircle } from "lucide-react";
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

export function MaterialDetailsPage() {
  const { materialCode } = useParams<{ materialCode: string }>();
  const { user } = useAuth();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const [proposalOpen, setProposalOpen] = useState(false);
  const [stockOpen, setStockOpen] = useState(false);
  const [stockMode, setStockMode] = useState<"receive" | "adjust">("receive");
  const [stockQty, setStockQty] = useState("25");
  const [stockNote, setStockNote] = useState("Warehouse dock receipt");
  const [qty, setQty] = useState("70");
  const [reason, setReason] = useState("");
  const [feedback, setFeedback] = useState("");

  const { data: mat, isLoading } = useQuery({
    queryKey: ["material-detail", materialCode],
    queryFn: () => apiFetch<any>(`/api/inventory/${materialCode}`),
    enabled: Boolean(materialCode),
  });

  const createProposalMut = useMutation({
    mutationFn: () =>
      apiFetch<any>("/api/proposals", {
        method: "POST",
        body: JSON.stringify({
          material_id: mat.id,
          proposed_qty: Number(qty),
          reason: reason || `Replenishment for ${mat.material_code} (${mat.status})`,
        }),
      }),
    onSuccess: (res) => {
      setProposalOpen(false);
      setFeedback(`Created PO Proposal ${res.proposal_code} (Pending Approval).`);
      void qc.invalidateQueries({ queryKey: ["proposals"] });
    },
  });

  const stockEventMut = useMutation({
    mutationFn: () =>
      apiFetch<any>("/api/events/ingest", {
        method: "POST",
        body: JSON.stringify({
          event_id: `UI-${stockMode.toUpperCase()}-${Date.now()}`,
          event_type: stockMode === "receive" ? "InventoryReceived" : "InventoryAdjusted",
          source: "WMS-Scanner",
          entity_id: mat.material_code,
          payload:
            stockMode === "receive"
              ? { quantity: Math.abs(Number(stockQty)), notes: stockNote }
              : { delta: Number(stockQty), reason: stockNote },
        }),
      }),
    onSuccess: (res) => {
      setStockOpen(false);
      setFeedback(res.message);
      void qc.invalidateQueries();
    },
  });

  if (isLoading || !mat) return <LoadingState label="Loading material details..." />;

  const canCreateProposal = ["INVENTORY_PLANNER", "PROCUREMENT_MANAGER", "ADMIN"].includes(user?.role_name || "");

  return (
    <div>
      <div className="mb-3">
        <Link to="/inventory" className="inline-flex items-center gap-1 text-xs font-medium text-[#2563EB] hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Inventory
        </Link>
      </div>

      <PageHeader
        title={`${mat.material_code} — ${mat.name}`}
        description={`${mat.category} · Unit: ${mat.unit} · Supplier: ${mat.supplier_name} (${mat.lead_time_days}d lead time)`}
        actions={
          canCreateProposal && (
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="outline" size="sm" onClick={() => setStockOpen(true)}>
                <PackagePlus className="h-4 w-4" />
                Receive / Adjust Stock
              </Button>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  setQty(String(Math.max(25, mat.projected_shortage_qty + mat.safety_stock)));
                  setReason(`Cover ${mat.projected_shortage_qty} ${mat.unit} shortage and protect ${mat.safety_stock} ${mat.unit} safety stock.`);
                  setProposalOpen(true);
                }}
              >
                <PlusCircle className="h-4 w-4" />
                Create Purchase Proposal
              </Button>
            </div>
          )
        }
      />

      {feedback && (
        <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-[#16A34A] flex items-center justify-between">
          <span>{feedback}</span>
          <button onClick={() => navigate("/purchase-orders")} className="underline">Review in Purchase Orders →</button>
        </div>
      )}

      {/* Formula Breakdown Card */}
      <Card className="mb-6" title="Net Availability Calculation" subtitle="All figures computed dynamically by the backend">
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-4 items-center">
          <div className="rounded-lg bg-slate-50 dark:bg-slate-800 p-3">
            <div className="text-xs text-slate-500">On-Hand</div>
            <div className="text-lg font-semibold">{mat.on_hand_qty} {mat.unit}</div>
          </div>
          <div className="rounded-lg bg-blue-50 dark:bg-blue-950/40 p-3">
            <div className="text-xs text-[#2563EB]">+ Confirmed Incoming</div>
            <div className="text-lg font-semibold text-[#2563EB]">{mat.confirmed_incoming_qty} {mat.unit}</div>
            {mat.unconfirmed_po_qty > 0 && (
              <div className="text-[11px] text-slate-500">Excludes {mat.unconfirmed_po_qty} unconfirmed</div>
            )}
          </div>
          <div className="rounded-lg bg-slate-50 dark:bg-slate-800 p-3">
            <div className="text-xs text-slate-500">− Allocated</div>
            <div className="text-lg font-semibold">{mat.allocated_qty} {mat.unit}</div>
          </div>
          <div className="rounded-lg border-2 border-[#172554]/20 dark:border-blue-700 p-3">
            <div className="text-xs text-slate-500">= Net Availability</div>
            <div className="text-lg font-bold text-[#172554] dark:text-blue-300">{mat.net_availability} {mat.unit}</div>
          </div>
          <div className="rounded-lg bg-slate-50 dark:bg-slate-800 p-3">
            <div className="text-xs text-slate-500">Status &amp; Shortage</div>
            <div className="mt-1 flex items-center gap-2">
              <StatusBadge status={mat.status} />
              {mat.projected_shortage_qty > 0 && (
                <span className="text-xs font-semibold text-[#DC2626]">-{mat.projected_shortage_qty}</span>
              )}
            </div>
          </div>
        </div>
        <div className="mt-3 text-xs text-slate-600 dark:text-slate-400">
          Formula: <code>{mat.formula_breakdown}</code> · Safety Stock: {mat.safety_stock} {mat.unit} · Reorder Point: {mat.reorder_point} {mat.unit}
        </div>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-6">
        <Card title="Related Customer Orders" subtitle="Orders demanding this raw material">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                  <th className="py-2 pr-3">Order</th>
                  <th className="py-2 pr-3">CRD</th>
                  <th className="py-2 pr-3 text-right">Required</th>
                  <th className="py-2 pr-3 text-right">Allocated</th>
                  <th className="py-2 pr-3 text-right">Shortage</th>
                  <th className="py-2">Risk</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {(mat.related_orders || []).map((o: any) => (
                  <tr key={o.order_code}>
                    <td className="py-2 pr-3">
                      <Link to={`/orders/${o.order_code}`} className="font-semibold text-[#2563EB] hover:underline">
                        {o.order_code}
                      </Link>
                      <div className="text-slate-500">{o.customer_name}</div>
                    </td>
                    <td className="py-2 pr-3">{o.crd_date}</td>
                    <td className="py-2 pr-3 text-right">{o.required_qty}</td>
                    <td className="py-2 pr-3 text-right">{o.allocated_qty}</td>
                    <td className="py-2 pr-3 text-right font-semibold text-[#DC2626]">{o.shortage_qty}</td>
                    <td className="py-2"><StatusBadge status={o.risk_level} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card title="Incoming Purchase Orders & Supplier" subtitle="Confirmed vs draft purchase orders">
          {mat.supplier && (
            <div className="mb-4 rounded-lg border border-slate-200 dark:border-slate-800 p-3 text-xs">
              <div className="font-semibold text-slate-900 dark:text-slate-100">{mat.supplier.name} ({mat.supplier.supplier_code})</div>
              <div className="text-slate-500 mt-0.5">
                Contact: {mat.supplier.contact_name} ({mat.supplier.contact_email}) · Standard Lead Time: {mat.supplier.standard_lead_time_days} days
              </div>
            </div>
          )}
          <div className="space-y-2">
            {(mat.incoming_purchase_orders || []).length === 0 ? (
              <p className="text-xs text-slate-500">No open purchase orders for this material.</p>
            ) : (
              mat.incoming_purchase_orders.map((po: any) => (
                <div key={po.po_number} className="flex items-center justify-between rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-2 text-xs">
                  <div>
                    <Link to={`/purchase-orders/${po.po_number}`} className="font-semibold text-[#2563EB] hover:underline">
                      {po.po_number}
                    </Link>
                    <div className="text-slate-500">
                      ETA: {po.expected_delivery_date} · {po.is_confirmed ? "Confirmed supply" : "Unconfirmed (excluded from Net Avail.)"}
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="font-semibold">{po.remaining_qty} {mat.unit}</div>
                    <StatusBadge status={po.status} />
                  </div>
                </div>
              ))
            )}
          </div>
        </Card>
      </div>

      <Card title="Inventory Movement History" subtitle="Receipts, adjustments, allocations, and releases">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                <th className="py-2 pr-3">Timestamp</th>
                <th className="py-2 pr-3">Type</th>
                <th className="py-2 pr-3 text-right">Delta</th>
                <th className="py-2 pr-3 text-right">On-Hand After</th>
                <th className="py-2 pr-3">Reference</th>
                <th className="py-2">Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {(mat.movements || []).map((mv: any) => (
                <tr key={mv.id}>
                  <td className="py-2 pr-3 text-slate-500">{new Date(mv.created_at).toLocaleString()}</td>
                  <td className="py-2 pr-3 font-medium">{mv.movement_type}</td>
                  <td className="py-2 pr-3 text-right font-semibold">{mv.quantity_delta > 0 ? `+${mv.quantity_delta}` : mv.quantity_delta}</td>
                  <td className="py-2 pr-3 text-right">{mv.balance_after}</td>
                  <td className="py-2 pr-3 text-slate-500">{mv.reference_type}: {mv.reference_id}</td>
                  <td className="py-2 text-slate-600 dark:text-slate-300">{mv.notes}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <ConfirmModal
        open={proposalOpen}
        title={`Create Purchase Proposal for ${mat.material_code}`}
        description="This creates a Pending Approval proposal. No PO will be issued or supplier emailed without Procurement Manager approval."
        confirmLabel="Submit Proposal"
        variant="primary"
        loading={createProposalMut.isPending}
        onConfirm={() => createProposalMut.mutate()}
        onClose={() => setProposalOpen(false)}
      >
        <div className="space-y-3 text-xs">
          <div>
            <label className="block font-medium mb-1">Proposed Quantity ({mat.unit})</label>
            <input
              type="number"
              min="1"
              value={qty}
              onChange={(e) => setQty(e.target.value)}
              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block font-medium mb-1">Justification</label>
            <textarea
              rows={2}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
            />
          </div>
        </div>
      </ConfirmModal>

      <ConfirmModal
        open={stockOpen}
        title={`Receive or Adjust Stock for ${mat.material_code}`}
        description="Processes an InventoryReceived or InventoryAdjusted event and updates Net Availability immediately."
        confirmLabel="Submit Stock Event"
        loading={stockEventMut.isPending}
        onConfirm={() => stockEventMut.mutate()}
        onClose={() => setStockOpen(false)}
      >
        <div className="space-y-3 text-xs">
          <div>
            <label className="block font-medium mb-1">Event Action</label>
            <select
              value={stockMode}
              onChange={(e) => setStockMode(e.target.value as any)}
              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
            >
              <option value="receive">Receive Stock (+ Quantity)</option>
              <option value="adjust">Cycle Count Adjustment (+/- Delta)</option>
            </select>
          </div>
          <div>
            <label className="block font-medium mb-1">Quantity ({mat.unit})</label>
            <input
              type="number"
              value={stockQty}
              onChange={(e) => setStockQty(e.target.value)}
              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block font-medium mb-1">Notes / Reason</label>
            <input
              value={stockNote}
              onChange={(e) => setStockNote(e.target.value)}
              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
            />
          </div>
        </div>
      </ConfirmModal>
    </div>
  );
}
