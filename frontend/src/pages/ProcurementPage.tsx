import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Mail, ShieldAlert, XCircle } from "lucide-react";
import { ErrorState, LoadingState, PageHeader, StatusBadge } from "../components/ui";
import { useAuth } from "../contexts/AuthContext";
import { apiRequest, formatDateShort, formatINR } from "../services/api";

export const ProcurementPage: React.FC = () => {
  const { hasRole, user } = useAuth();
  const queryClient = useQueryClient();
  const canApprove = hasRole("PROCUREMENT_MANAGER", "ADMINISTRATOR");

  const [editQty, setEditQty] = useState<Record<number, string>>({});
  const [chosenSup, setChosenSup] = useState<Record<number, number>>({});
  const [previewEmail, setPreviewEmail] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const { data: recs, isLoading, error, refetch } = useQuery({
    queryKey: ["procurement-recs"],
    queryFn: () => apiRequest<any[]>("/procurement/recommendations"),
  });

  const { data: pos } = useQuery({
    queryKey: ["purchase-orders"],
    queryFn: () => apiRequest<any[]>("/procurement/purchase-orders"),
  });

  const approveMutation = useMutation({
    mutationFn: ({ id, qty, supplierId }: { id: number; qty?: number; supplierId?: number }) =>
      apiRequest(`/procurement/recommendations/${id}/approve`, {
        method: "POST",
        body: JSON.stringify({
          approved_qty: qty || null,
          supplier_id: supplierId || null,
          comments: `Approved via UI by ${user?.username}`,
        }),
      }),
    onSuccess: (res: any) => {
      setFeedback(`Human approval recorded -> Created Purchase Order ${res.po_number} (${formatINR(res.total_amount)})`);
      queryClient.invalidateQueries();
    },
    onError: (err: Error) => setFeedback(`Blocked: ${err.message}`),
  });

  const rejectMutation = useMutation({
    mutationFn: (id: number) =>
      apiRequest(`/procurement/recommendations/${id}/reject`, {
        method: "POST",
        body: JSON.stringify({ comments: `Rejected by ${user?.username}` }),
      }),
    onSuccess: () => {
      setFeedback("Recommendation rejected and logged to audit trail.");
      queryClient.invalidateQueries();
    },
    onError: (err: Error) => setFeedback(`Blocked: ${err.message}`),
  });

  const markEmailedMutation = useMutation({
    mutationFn: (poId: number) =>
      apiRequest(`/procurement/purchase-orders/${poId}/mark-emailed`, { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries(),
  });

  if (isLoading) return <LoadingState label="Loading procurement recommendations..." />;
  if (error) return <ErrorState message={(error as Error).message} onRetry={() => refetch()} />;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Purchase Recommendations & Human Approval Gate"
        subtitle="AI prepares recommendations only. Only authorized Procurement Managers or Admins can approve Purchase Orders."
      />

      {!canApprove && (
        <div className="panel p-3.5 border-amber-500/40 bg-amber-950/10 flex items-center gap-2.5 text-xs text-amber-300">
          <ShieldAlert className="h-4 w-4 shrink-0" />
          <span>
            You are signed in as <strong>{user?.role}</strong>. View-only mode active: backend governance blocks PO approval unless signed in as{" "}
            <strong>PROCUREMENT_MANAGER</strong> or <strong>ADMINISTRATOR</strong>.
          </span>
        </div>
      )}

      {feedback && (
        <div className="panel p-3 border-cyan-500/40 text-xs text-cyan-300 font-mono">{feedback}</div>
      )}

      <div className="space-y-3">
        {(recs || []).map((r) => {
          const isPending = r.status === "PENDING_APPROVAL";
          const currentQty = editQty[r.id] ?? String(r.suggested_qty);
          const currentSupId = chosenSup[r.id] ?? r.preferred_supplier_id;

          return (
            <div key={r.id} className="panel p-4 space-y-3">
              <div className="flex flex-col md:flex-row md:items-center justify-between gap-2 border-b border-[#1B253B] pb-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-bold text-cyan-400 text-xs">{r.recommendation_code}</span>
                    <StatusBadge status={r.status} />
                    <span className="text-[11px] font-mono text-slate-400">by {r.created_by_agent}</span>
                  </div>
                  <h3 className="text-sm font-semibold text-white mt-1">
                    {r.material_name} <span className="font-mono text-xs text-slate-400">({r.sku})</span>
                  </h3>
                </div>
                <div className="text-right font-mono">
                  <div className="text-base font-bold text-white">{formatINR(r.total_estimated_cost)}</div>
                  <div className="text-[11px] text-slate-400">
                    Unit: {formatINR(r.estimated_unit_cost)} • ETA: {formatDateShort(r.expected_delivery_date)}
                  </div>
                </div>
              </div>

              <p className="text-xs text-slate-300 leading-relaxed">{r.reason}</p>

              <div className="flex flex-wrap gap-2 text-[11px]">
                <span className="px-2 py-1 rounded bg-[#090E1B] border border-[#1B253B] text-emerald-300">
                  CRD Impact: {r.expected_crd_impact}
                </span>
                {r.related_orders?.map((ord: string) => (
                  <span key={ord} className="px-2 py-1 rounded bg-blue-500/10 border border-blue-500/30 font-mono text-blue-300">
                    {ord}
                  </span>
                ))}
              </div>

              <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pt-2 border-t border-[#1B253B]">
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <label className="text-slate-400">Qty ({r.unit}):</label>
                  <input
                    type="number"
                    disabled={!isPending || !canApprove}
                    value={currentQty}
                    onChange={(e) => setEditQty({ ...editQty, [r.id]: e.target.value })}
                    className="w-24 px-2 py-1 rounded bg-[#090E1B] border border-[#1B253B] font-mono text-white disabled:opacity-60"
                  />
                  <label className="text-slate-400 ml-2">Supplier:</label>
                  <select
                    disabled={!isPending || !canApprove}
                    value={currentSupId}
                    onChange={(e) => setChosenSup({ ...chosenSup, [r.id]: Number(e.target.value) })}
                    className="px-2 py-1 rounded bg-[#090E1B] border border-[#1B253B] text-white disabled:opacity-60"
                  >
                    {(r.supplier_options || []).map((opt: any) => (
                      <option key={opt.supplier_id} value={opt.supplier_id}>
                        {opt.supplier_name} ({formatINR(opt.unit_cost)}, {opt.lead_time_days}d LT, {opt.reliability_score} rel)
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    onClick={() => setPreviewEmail(r.email_draft_preview)}
                    className="px-2.5 py-1.5 rounded bg-[#090E1B] border border-[#1B253B] hover:border-cyan-500/40 text-xs text-slate-300 flex items-center gap-1.5"
                  >
                    <Mail className="h-3.5 w-3.5 text-cyan-400" /> Email Draft Preview
                  </button>
                  {isPending && (
                    <>
                      <button
                        disabled={!canApprove || approveMutation.isPending}
                        onClick={() =>
                          approveMutation.mutate({
                            id: r.id,
                            qty: Number(currentQty),
                            supplierId: currentSupId,
                          })
                        }
                        className="px-3 py-1.5 rounded bg-emerald-600 hover:bg-emerald-500 disabled:opacity-40 text-xs font-semibold text-white flex items-center gap-1.5"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" /> Approve & Create PO
                      </button>
                      <button
                        disabled={!canApprove || rejectMutation.isPending}
                        onClick={() => rejectMutation.mutate(r.id)}
                        className="px-3 py-1.5 rounded bg-red-600/80 hover:bg-red-500 disabled:opacity-40 text-xs font-semibold text-white flex items-center gap-1.5"
                      >
                        <XCircle className="h-3.5 w-3.5" /> Reject
                      </button>
                    </>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Email Draft Preview Modal */}
      {previewEmail && (
        <div className="panel p-4 border-cyan-500/40 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-cyan-400 uppercase tracking-wider">
              Manual Supplier Email Draft Preview (Never Auto-Sent)
            </span>
            <button onClick={() => setPreviewEmail(null)} className="text-xs text-slate-400 hover:text-white">
              Close
            </button>
          </div>
          <pre className="p-3 rounded bg-[#070B14] border border-[#1B253B] text-xs text-slate-300 whitespace-pre-wrap font-mono">
            {previewEmail}
          </pre>
        </div>
      )}

      {/* Approved Purchase Orders */}
      <div className="panel p-4 space-y-3">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
          Human-Approved Purchase Orders ({(pos || []).length})
        </h3>
        {(pos || []).length === 0 ? (
          <div className="text-xs text-slate-500 py-4">No purchase orders approved yet. Approve a recommendation above to generate a PO.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-[#1B253B] text-[11px] uppercase text-slate-400">
                  <th className="py-2 px-3">PO Number</th>
                  <th className="py-2 px-3">Supplier</th>
                  <th className="py-2 px-3">Items</th>
                  <th className="py-2 px-3 text-right">Amount</th>
                  <th className="py-2 px-3">Approved By</th>
                  <th className="py-2 px-3">Status</th>
                  <th className="py-2 px-3 text-right">Human Email Dispatch</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1B253B]/70">
                {(pos || []).map((po) => (
                  <tr key={po.id}>
                    <td className="py-2 px-3 font-mono font-bold text-cyan-400">{po.po_number}</td>
                    <td className="py-2 px-3 text-white">{po.supplier_name}</td>
                    <td className="py-2 px-3 text-slate-300">
                      {po.items.map((it: any) => `${it.material_name} (${it.quantity})`).join(", ")}
                    </td>
                    <td className="py-2 px-3 text-right font-mono">{formatINR(po.total_amount)}</td>
                    <td className="py-2 px-3 font-mono text-emerald-400">{po.approved_by}</td>
                    <td className="py-2 px-3"><StatusBadge status={po.status} /></td>
                    <td className="py-2 px-3 text-right">
                      {po.email_dispatched_by_human ? (
                        <span className="text-[11px] text-emerald-400 font-mono">Dispatched by human</span>
                      ) : (
                        <button
                          disabled={!canApprove}
                          onClick={() => markEmailedMutation.mutate(po.id)}
                          className="px-2.5 py-1 rounded bg-blue-600/20 border border-blue-500/40 text-[11px] text-blue-300 disabled:opacity-40"
                        >
                          Approve & Send Email
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
