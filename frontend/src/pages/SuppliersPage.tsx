import React, { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MapPin, Plus } from "lucide-react";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";
import { Button, Card, ConfirmModal, LoadingState, PageHeader, StatusBadge } from "../components/ui/DesignSystem";

export function SuppliersPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [addOpen, setAddOpen] = useState(false);
  const [supCode, setSupCode] = useState("");
  const [supName, setSupName] = useState("");
  const [contactName, setContactName] = useState("");
  const [contactEmail, setContactEmail] = useState("");
  const [country, setCountry] = useState("India (Bengaluru)");
  const [leadTime, setLeadTime] = useState("7");
  const [errorMsg, setErrorMsg] = useState("");
  const [feedback, setFeedback] = useState("");

  const { data: suppliers, isLoading } = useQuery({
    queryKey: ["suppliers"],
    queryFn: () => apiFetch<any[]>("/api/suppliers"),
  });

  const canAdd = ["PROCUREMENT_MANAGER", "INVENTORY_PLANNER", "ADMIN"].includes(user?.role_name || "");

  const createSupMut = useMutation({
    mutationFn: () =>
      apiFetch<any>("/api/suppliers", {
        method: "POST",
        body: JSON.stringify({
          supplier_code: supCode,
          name: supName,
          contact_name: contactName,
          contact_email: contactEmail,
          country,
          standard_lead_time_days: Number(leadTime),
        }),
      }),
    onSuccess: (res) => {
      setAddOpen(false);
      setErrorMsg("");
      setSupCode("");
      setSupName("");
      setFeedback(`Onboarded supplier ${res.supplier_code} (${res.name}).`);
      void qc.invalidateQueries();
    },
    onError: (err: any) => setErrorMsg(err.message || "Failed to add supplier."),
  });

  if (isLoading) return <LoadingState label="Loading supplier profiles..." />;

  return (
    <div>
      <PageHeader
        title="Supplier Performance & Profiles"
        description="Track lead times, historical delivery reliability, active purchase orders, and supply risk indicators."
        actions={
          canAdd && (
            <Button size="sm" onClick={() => setAddOpen(true)}>
              <Plus className="h-4 w-4" /> Add Supplier
            </Button>
          )
        }
      />

      {feedback && (
        <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-[#16A34A]">
          {feedback}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {(suppliers || []).map((s) => (
          <Card
            key={s.id}
            title={`${s.name} (${s.supplier_code})`}
            subtitle={`${s.country} · Contact: ${s.contact_name || "—"} (${s.contact_email || "—"})`}
            action={
              <div className="flex items-center gap-1.5">
                <span className="inline-flex items-center gap-1 text-[11px] font-medium text-blue-600 dark:text-blue-400 bg-blue-50 dark:bg-blue-950/60 px-2 py-0.5 rounded-md border border-blue-200 dark:border-blue-900">
                  <MapPin className="h-3 w-3" /> GPS Origin
                </span>
                <StatusBadge status={`${s.risk_indicator} RISK`} />
              </div>
            }
          >
            <div className="grid grid-cols-4 gap-2 mb-4 text-xs">
              <div className="rounded-lg bg-slate-50 dark:bg-slate-800 p-2.5">
                <div className="text-slate-500">On-Time Rate</div>
                <div className="text-sm font-semibold mt-0.5">
                  {s.on_time_delivery_rate !== null ? `${s.on_time_delivery_rate}%` : "No data"}
                </div>
              </div>
              <div className="rounded-lg bg-slate-50 dark:bg-slate-800 p-2.5">
                <div className="text-slate-500">Delayed / Total</div>
                <div className="text-sm font-semibold mt-0.5">{s.delayed_deliveries} / {s.total_deliveries}</div>
              </div>
              <div className="rounded-lg bg-slate-50 dark:bg-slate-800 p-2.5">
                <div className="text-slate-500">Std. Lead Time</div>
                <div className="text-sm font-semibold mt-0.5">{s.standard_lead_time_days}d</div>
              </div>
              <div className="rounded-lg bg-slate-50 dark:bg-slate-800 p-2.5">
                <div className="text-slate-500">Avg. Delay</div>
                <div className="text-sm font-semibold mt-0.5">{s.avg_delay_days}d</div>
              </div>
            </div>

            <div className="text-xs space-y-2">
              <div>
                <span className="font-semibold text-slate-700 dark:text-slate-200">Materials Supplied: </span>
                {s.materials_supplied.length === 0 ? (
                  <span className="text-slate-400">None linked yet</span>
                ) : (
                  s.materials_supplied.map((m: any, i: number) => (
                    <React.Fragment key={m.material_code}>
                      {i > 0 && ", "}
                      <Link to={`/inventory/${m.material_code}`} className="text-[#2563EB] hover:underline">
                        {m.material_code}
                      </Link>
                    </React.Fragment>
                  ))
                )}
              </div>
              {s.incoming_pos.length > 0 && (
                <div>
                  <span className="font-semibold text-slate-700 dark:text-slate-200">Open POs: </span>
                  {s.incoming_pos.map((p: any, i: number) => (
                    <React.Fragment key={p.po_number}>
                      {i > 0 && " · "}
                      <Link to={`/purchase-orders/${p.po_number}`} className="text-[#2563EB] hover:underline">
                        {p.po_number} ({p.status})
                      </Link>
                    </React.Fragment>
                  ))}
                </div>
              )}
            </div>
          </Card>
        ))}
      </div>

      <ConfirmModal
        open={addOpen}
        title="Add Supplier"
        description="Onboard a new raw material supplier into ClarityStock AI."
        confirmLabel="Add Supplier"
        loading={createSupMut.isPending}
        onConfirm={() => createSupMut.mutate()}
        onClose={() => setAddOpen(false)}
      >
        <div className="space-y-3 text-xs">
          {errorMsg && <div className="text-[#DC2626] font-medium">{errorMsg}</div>}
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="block font-medium mb-1">Supplier Code</label>
              <input value={supCode} onChange={(e) => setSupCode(e.target.value)} placeholder="SUP-007" className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block font-medium mb-1">Standard Lead Time (d)</label>
              <input type="number" min="1" value={leadTime} onChange={(e) => setLeadTime(e.target.value)} className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            </div>
          </div>
          <div>
            <label className="block font-medium mb-1">Supplier Name</label>
            <input value={supName} onChange={(e) => setSupName(e.target.value)} placeholder="Nordic Alloys GmbH" className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="block font-medium mb-1">Contact Name</label>
              <input value={contactName} onChange={(e) => setContactName(e.target.value)} placeholder="Alex Morgan" className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block font-medium mb-1">Contact Email</label>
              <input value={contactEmail} onChange={(e) => setContactEmail(e.target.value)} placeholder="orders@supplier.com" className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            </div>
          </div>
          <div>
            <label className="block font-medium mb-1 flex items-center gap-1.5 text-slate-800 dark:text-slate-200">
              <MapPin className="h-3.5 w-3.5 text-[#2563EB]" />
              Dispatch Location & City (Used for GPS Tracking)
            </label>
            <input
              value={country}
              onChange={(e) => setCountry(e.target.value)}
              placeholder="e.g. India (Jamshedpur), Pune, Chennai, Mumbai, Delhi, Gujarat"
              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm font-medium"
            />
            <span className="text-[11px] text-slate-400 mt-1 block">
              The Live Logistics Tracker uses this place name to set the supplier's GPS coordinates, highway waypoints, and transit distance to factory Dock 4 (Bengaluru).
            </span>
          </div>
        </div>
      </ConfirmModal>
    </div>
  );
}
