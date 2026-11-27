import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle, Eye } from "lucide-react";
import { ErrorState, LoadingState, PageHeader, StatusBadge } from "../components/ui";
import { apiRequest, formatDateTimeShort } from "../services/api";

export const AlertsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("OPEN");

  const { data: alerts, isLoading, error, refetch } = useQuery({
    queryKey: ["alerts"],
    queryFn: () => apiRequest<any[]>("/alerts"),
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: number; status: string }) =>
      apiRequest(`/alerts/${id}/status`, { method: "POST", body: JSON.stringify({ status }) }),
    onSuccess: () => queryClient.invalidateQueries(),
  });

  if (isLoading) return <LoadingState label="Loading early-warning alerts..." />;
  if (error) return <ErrorState message={(error as Error).message} onRetry={() => refetch()} />;

  const filtered = (alerts || []).filter(
    (a) => statusFilter === "ALL" || a.resolution_status === statusFilter
  );

  return (
    <div className="space-y-5">
      <PageHeader
        title="Early Warning & Alert Engine"
        subtitle="Proactive detection of stock-outs, CRD risks, delayed shipments, stale telemetry feeds, and DLQ failures"
      />

      <div className="flex gap-1.5">
        {["OPEN", "ACKNOWLEDGED", "RESOLVED", "ALL"].map((st) => (
          <button
            key={st}
            onClick={() => setStatusFilter(st)}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${
              statusFilter === st
                ? "bg-blue-600/20 border-blue-500 text-blue-300"
                : "bg-[#0D1322] border-[#1B253B] text-slate-400"
            }`}
          >
            {st}
          </button>
        ))}
      </div>

      <div className="space-y-3">
        {filtered.length === 0 ? (
          <div className="panel p-8 text-center text-xs text-slate-400">No alerts matching filter "{statusFilter}".</div>
        ) : (
          filtered.map((a) => (
            <div key={a.id} className="panel p-4 space-y-2.5">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-bold text-cyan-400">{a.alert_code}</span>
                  <StatusBadge status={a.severity} />
                  <StatusBadge status={a.resolution_status} />
                  <span className="text-[11px] font-mono text-slate-400">
                    {a.alert_type} • {a.affected_entity_id}
                  </span>
                </div>
                <span className="text-[11px] font-mono text-slate-400">
                  Role: {a.assigned_role} • {formatDateTimeShort(a.created_at)}
                </span>
              </div>

              <h3 className="text-sm font-semibold text-white">{a.title}</h3>
              <p className="text-xs text-slate-300 leading-relaxed">{a.reason}</p>

              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-2 border-t border-[#1B253B]">
                <div className="text-xs text-cyan-300">
                  <strong>Recommended Action:</strong> {a.recommended_action}
                </div>
                {a.resolution_status !== "RESOLVED" && (
                  <div className="flex gap-2 shrink-0">
                    {a.resolution_status === "OPEN" && (
                      <button
                        onClick={() => statusMutation.mutate({ id: a.id, status: "ACKNOWLEDGED" })}
                        className="px-2.5 py-1 rounded bg-[#090E1B] border border-[#1B253B] text-xs text-slate-300 hover:text-white flex items-center gap-1"
                      >
                        <Eye className="h-3.5 w-3.5" /> Acknowledge
                      </button>
                    )}
                    <button
                      onClick={() => statusMutation.mutate({ id: a.id, status: "RESOLVED" })}
                      className="px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white flex items-center gap-1"
                    >
                      <CheckCircle className="h-3.5 w-3.5" /> Resolve
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
};
