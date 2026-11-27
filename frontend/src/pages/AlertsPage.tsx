import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Eye } from "lucide-react";
import { apiFetch } from "../lib/api";
import { Button, Card, LoadingState, PageHeader, StatusBadge } from "../components/ui/DesignSystem";

export function AlertsPage() {
  const qc = useQueryClient();
  const [severity, setSeverity] = useState("ALL");
  const [onlyRelevant, setOnlyRelevant] = useState(false);

  const { data: alerts, isLoading } = useQuery({
    queryKey: ["alerts", severity],
    queryFn: () => apiFetch<any[]>(`/api/alerts?severity=${encodeURIComponent(severity)}`),
  });

  const readMut = useMutation({
    mutationFn: (id: number) => apiFetch(`/api/alerts/${id}/read`, { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["alerts"] }),
  });

  const ackMut = useMutation({
    mutationFn: (id: number) => apiFetch(`/api/alerts/${id}/acknowledge`, { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries(),
  });

  if (isLoading) return <LoadingState label="Loading alerts..." />;

  const list = (alerts || []).filter((a) => !onlyRelevant || a.relevant_to_me);

  return (
    <div>
      <PageHeader
        title="Alerts & Notifications"
        description="Proactive alerts for critical shortages, CRD risks, supplier delays, and event pipeline anomalies."
      />

      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div className="flex gap-2">
            {["ALL", "CRITICAL", "HIGH", "MEDIUM", "LOW"].map((sev) => (
              <button
                key={sev}
                onClick={() => setSeverity(sev)}
                className={`rounded-lg border px-3 py-1.5 text-xs font-medium ${
                  severity === sev
                    ? "bg-[#172554] text-white border-[#172554]"
                    : "bg-white dark:bg-slate-800 border-slate-200 dark:border-slate-700"
                }`}
              >
                {sev}
              </button>
            ))}
          </div>
          <label className="inline-flex items-center gap-2 text-xs cursor-pointer">
            <input
              type="checkbox"
              checked={onlyRelevant}
              onChange={(e) => setOnlyRelevant(e.target.checked)}
              className="rounded border-slate-300"
            />
            Show only alerts targeted to my role
          </label>
        </div>

        <div className="space-y-3">
          {list.map((a) => (
            <div
              key={a.id}
              className={`rounded-xl border p-4 ${
                a.is_read
                  ? "border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900"
                  : "border-blue-200 dark:border-blue-900 bg-blue-50/40 dark:bg-blue-950/20"
              }`}
            >
              <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge status={a.severity} />
                    <span className="text-xs font-semibold text-slate-500">{a.alert_type}</span>
                    <span className="text-[11px] text-slate-400">{a.alert_code} · {new Date(a.created_at).toLocaleString()}</span>
                    {a.is_acknowledged && <StatusBadge status="RESOLVED" />}
                  </div>
                  <div className="text-sm font-semibold text-slate-900 dark:text-slate-100">{a.title}</div>
                  <div className="text-xs text-slate-600 dark:text-slate-300">
                    <strong>Root cause:</strong> {a.root_cause}
                  </div>
                  <div className="text-xs text-[#2563EB]">
                    <strong>Recommended response:</strong> {a.recommended_response}
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  {!a.is_read && (
                    <Button size="sm" variant="outline" onClick={() => readMut.mutate(a.id)}>
                      <Eye className="h-3.5 w-3.5" /> Mark Read
                    </Button>
                  )}
                  {!a.is_acknowledged && (
                    <Button size="sm" variant="primary" onClick={() => ackMut.mutate(a.id)}>
                      <CheckCircle2 className="h-3.5 w-3.5" /> Acknowledge
                    </Button>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
