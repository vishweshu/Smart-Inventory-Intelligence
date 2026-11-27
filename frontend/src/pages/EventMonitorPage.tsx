import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Play, RefreshCw, RotateCcw } from "lucide-react";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";
import { Button, Card, LoadingState, PageHeader, StatusBadge } from "../components/ui/DesignSystem";

export function EventMonitorPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [feedback, setFeedback] = useState("");

  const { data: health, isLoading: hLoading } = useQuery({
    queryKey: ["feed-health"],
    queryFn: () => apiFetch<any>("/api/events/feed-health"),
  });

  const { data: evtData, isLoading: eLoading } = useQuery({
    queryKey: ["events-list"],
    queryFn: () => apiFetch<any>("/api/events"),
  });

  const simMut = useMutation({
    mutationFn: (scenario: string) =>
      apiFetch<any>(`/api/events/simulate?scenario=${encodeURIComponent(scenario)}`, { method: "POST" }),
    onSuccess: (res) => {
      setFeedback(`Simulated Event ${res.event_id} -> ${res.outcome}: ${res.message}`);
      void qc.invalidateQueries();
    },
    onError: (err: any) => setFeedback(err.message),
  });

  const replayMut = useMutation({
    mutationFn: (eventId: string) => apiFetch<any>(`/api/events/replay/${eventId}`, { method: "POST" }),
    onSuccess: (res) => {
      setFeedback(`Replay ${res.event_id} -> ${res.outcome}: ${res.message}`);
      void qc.invalidateQueries();
    },
    onError: (err: any) => setFeedback(err.message),
  });

  if (hLoading || eLoading) return <LoadingState label="Loading event pipeline & feed health..." />;

  const summary = health?.summary || {};
  const canReplay = ["ADMIN", "OPERATIONS_MANAGER"].includes(user?.role_name || "");

  return (
    <div>
      <PageHeader
        title="Streaming Event & Feed Monitor"
        description="Idempotent event ingestion, duplicate protection, Dead-Letter Queue replay, and feed heartbeat monitoring."
        actions={
          <Button variant="outline" size="sm" onClick={() => void qc.invalidateQueries()}>
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </Button>
        }
      />

      {feedback && (
        <div className="mb-4 rounded-lg border border-blue-200 bg-blue-50 px-4 py-2.5 text-xs font-medium text-[#172554]">
          {feedback}
        </div>
      )}

      {/* Pipeline Summary KPIs */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-4 mb-6">
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
          <div className="text-xs text-slate-500">Total Processed Logs</div>
          <div className="mt-1 text-2xl font-semibold">{summary.total_events}</div>
        </div>
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
          <div className="text-xs text-slate-500">Successful</div>
          <div className="mt-1 text-2xl font-semibold text-[#16A34A]">{summary.successful_events}</div>
        </div>
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
          <div className="text-xs text-slate-500">Failed / DLQ</div>
          <div className="mt-1 text-2xl font-semibold text-[#DC2626]">{summary.failed_events}</div>
        </div>
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
          <div className="text-xs text-slate-500">Blocked Duplicates</div>
          <div className="mt-1 text-2xl font-semibold text-[#D97706]">{summary.duplicate_events}</div>
        </div>
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
          <div className="text-xs text-slate-500">Avg. Latency</div>
          <div className="mt-1 text-2xl font-semibold">{summary.avg_latency_ms} ms</div>
        </div>
      </div>

      {/* Feed Health Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        {(health?.feeds || []).map((f: any) => (
          <Card key={f.source} title={f.source} action={<StatusBadge status={f.status} />}>
            <div className="space-y-1.5 text-xs text-slate-600 dark:text-slate-300">
              <div>Mode: <strong>{f.is_simulated ? "Simulated Stream" : "Live Integration"}</strong></div>
              <div>Last event: {f.minutes_since_last_event !== null ? `${f.minutes_since_last_event}m ago` : "Never"}</div>
              <div>Failure rate: {f.failure_rate_pct}% · Dup rate: {f.duplicate_rate_pct}%</div>
              <div>Avg latency: {f.avg_latency_ms} ms</div>
            </div>
          </Card>
        ))}
      </div>

      {/* Event Pipeline Tester & Webhook Trigger */}
      <Card
        className="mb-6"
        title="Event Ingestion & Pipeline Tester"
        subtitle="Trigger real-time inventory, supplier delay, order creation, and duplicate-idempotency verification events"
      >
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" onClick={() => simMut.mutate("inventory_receipt")} loading={simMut.isPending}>
            <Play className="h-3.5 w-3.5" /> Simulate RM-102 Receipt (+25)
          </Button>
          <Button size="sm" variant="outline" onClick={() => simMut.mutate("inventory_adjustment")} loading={simMut.isPending}>
            <Play className="h-3.5 w-3.5" /> Simulate RM-205 Scrap (-10)
          </Button>
          <Button size="sm" variant="outline" onClick={() => simMut.mutate("supplier_delay")} loading={simMut.isPending}>
            <Play className="h-3.5 w-3.5" /> Simulate Supplier Delay (+4d)
          </Button>
          <Button size="sm" variant="outline" onClick={() => simMut.mutate("new_order")} loading={simMut.isPending}>
            <Play className="h-3.5 w-3.5" /> Simulate New Customer Order
          </Button>
          <Button size="sm" variant="outline" onClick={() => simMut.mutate("duplicate_test")} loading={simMut.isPending}>
            <Play className="h-3.5 w-3.5" /> Test Duplicate Idempotency
          </Button>
        </div>
      </Card>

      {/* Event History & DLQ */}
      <Card title="Event History & Dead-Letter Queue" subtitle="Authorized users can replay failed/DLQ events or verify idempotency">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                <th className="py-2.5 pr-3">Event ID</th>
                <th className="py-2.5 pr-3">Type</th>
                <th className="py-2.5 pr-3">Source</th>
                <th className="py-2.5 pr-3">Entity</th>
                <th className="py-2.5 pr-3">Status</th>
                <th className="py-2.5 pr-3">Latency</th>
                <th className="py-2.5 pr-3">Detail / Error</th>
                <th className="py-2.5">Replay</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {(evtData?.events || []).map((e: any) => (
                <tr key={e.id}>
                  <td className="py-2.5 pr-3 font-mono font-medium">
                    {e.event_id}
                    {e.is_simulated && (
                      <span className="ml-1.5 rounded bg-amber-50 dark:bg-amber-950/60 px-1 py-0.5 text-[10px] text-[#D97706]">
                        SIM
                      </span>
                    )}
                  </td>
                  <td className="py-2.5 pr-3">{e.event_type}</td>
                  <td className="py-2.5 pr-3">{e.source}</td>
                  <td className="py-2.5 pr-3">{e.entity_id}</td>
                  <td className="py-2.5 pr-3"><StatusBadge status={e.status} /></td>
                  <td className="py-2.5 pr-3">{e.processing_latency_ms ? `${e.processing_latency_ms} ms` : "—"}</td>
                  <td className="py-2.5 pr-3 text-slate-500 max-w-xs truncate">{e.error_message || JSON.stringify(e.payload)}</td>
                  <td className="py-2.5">
                    {canReplay && (
                      <button
                        onClick={() => replayMut.mutate(e.event_id)}
                        className="inline-flex items-center gap-1 text-[#2563EB] hover:underline"
                      >
                        <RotateCcw className="h-3 w-3" /> Replay
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
