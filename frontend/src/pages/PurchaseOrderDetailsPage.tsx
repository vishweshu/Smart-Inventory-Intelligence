import React, { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Check, Clock, PackageCheck, ShieldCheck, Truck } from "lucide-react";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";
import { Button, Card, LoadingState, PageHeader, StatusBadge } from "../components/ui/DesignSystem";
import { LocationTracker } from "../components/logistics/LocationTracker";

export function PurchaseOrderDetailsPage() {
  const { poNumber } = useParams<{ poNumber: string }>();
  const { user } = useAuth();
  const qc = useQueryClient();
  const [feedback, setFeedback] = useState("");

  const { data: po, isLoading } = useQuery({
    queryKey: ["po-detail", poNumber],
    queryFn: () => apiFetch<any>(`/api/purchase-orders/${poNumber}`),
    enabled: Boolean(poNumber),
  });

  const actionMut = useMutation({
    mutationFn: ({ action, delayDays }: { action: string; delayDays?: number }) =>
      apiFetch<any>(`/api/purchase-orders/${poNumber}/action`, {
        method: "POST",
        body: JSON.stringify({ action, delay_days: delayDays }),
      }),
    onSuccess: (res) => {
      setFeedback(res.message);
      void qc.invalidateQueries();
    },
    onError: (err: any) => setFeedback(err.message),
  });

  if (isLoading || !po) return <LoadingState label="Loading purchase order..." />;

  const canApprove = ["PROCUREMENT_MANAGER", "ADMIN"].includes(user?.role_name || "");

  return (
    <div>
      <div className="mb-3">
        <Link to="/purchase-orders" className="inline-flex items-center gap-1 text-xs font-medium text-[#2563EB] hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Purchase Orders
        </Link>
      </div>

      <PageHeader
        title={`Purchase Order ${po.po_number}`}
        description={`Expected Delivery: ${po.expected_delivery_date} · Total Cost: ₹${po.total_cost.toLocaleString("en-IN")}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={po.status} />
            {!po.is_confirmed && canApprove && (
              <Button size="sm" variant="primary" onClick={() => actionMut.mutate({ action: "confirm" })}>
                <Check className="h-3.5 w-3.5" /> Confirm PO
              </Button>
            )}
            {po.status === "CONFIRMED" && (
              <Button size="sm" variant="outline" onClick={() => actionMut.mutate({ action: "dispatch" })}>
                <Truck className="h-3.5 w-3.5" /> Mark Dispatched
              </Button>
            )}
            {["CONFIRMED", "IN_TRANSIT", "DELAYED"].includes(po.status) && (
              <>
                <Button size="sm" variant="success" onClick={() => actionMut.mutate({ action: "receive" })}>
                  <PackageCheck className="h-3.5 w-3.5" /> Receive Delivery
                </Button>
                <Button size="sm" variant="outline" onClick={() => actionMut.mutate({ action: "delay", delayDays: 3 })}>
                  <Clock className="h-3.5 w-3.5" /> Report +3d Delay
                </Button>
              </>
            )}
          </div>
        }
      />

      {feedback && (
        <div className="mb-4 rounded-lg border border-blue-200 bg-blue-50 px-4 py-2.5 text-xs font-medium text-[#172554]">
          {feedback}
        </div>
      )}

      {/* Live Inbound Location & Shipment Tracking */}
      <div className="mb-6">
        <LocationTracker
          tracking={po.tracking}
          poNumber={po.po_number}
          onRefresh={() => {
            void qc.invalidateQueries({ queryKey: ["po-detail", poNumber] });
          }}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-6">
        <Card title="Supplier & Authorization">
          <div className="space-y-2 text-xs">
            <div><strong>Supplier:</strong> {po.supplier?.name} ({po.supplier?.supplier_code})</div>
            <div><strong>Contact:</strong> {po.supplier?.contact_name} · {po.supplier?.contact_email}</div>
            <div><strong>Confirmed Incoming Supply:</strong> {po.is_confirmed ? "Yes (included in Net Availability)" : "No (Draft/Unconfirmed)"}</div>
            <div><strong>Created By:</strong> {po.created_by}</div>
            <div><strong>Approved By:</strong> {po.approved_by || "Pending / Seeded"}</div>
            <div><strong>Notes:</strong> {po.notes || "—"}</div>
            <div className="mt-3 flex items-center gap-2 rounded-lg bg-slate-50 dark:bg-slate-800 p-2.5 text-slate-600 dark:text-slate-300">
              <ShieldCheck className="h-4 w-4 text-[#16A34A]" />
              <span>External supplier dispatch remains manual; no automated emails are sent by AI.</span>
            </div>
          </div>
        </Card>

        <Card title="Line Items">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                <th className="py-2 pr-3">Material</th>
                <th className="py-2 pr-3 text-right">Ordered</th>
                <th className="py-2 pr-3 text-right">Received</th>
                <th className="py-2 text-right">Unit Cost</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {po.items.map((item: any, idx: number) => (
                <tr key={idx}>
                  <td className="py-2.5 pr-3">
                    <Link to={`/inventory/${item.material_code}`} className="font-semibold text-[#2563EB] hover:underline">
                      {item.material_code}
                    </Link>
                    <div className="text-slate-500">{item.material_name}</div>
                  </td>
                  <td className="py-2.5 pr-3 text-right">{item.ordered_qty} {item.unit}</td>
                  <td className="py-2.5 pr-3 text-right">{item.received_qty} {item.unit}</td>
                  <td className="py-2.5 text-right font-medium">₹{item.unit_cost.toLocaleString("en-IN")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>
    </div>
  );
}
