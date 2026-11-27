import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Radio, RotateCw, Send } from "lucide-react";
import { ErrorState, LoadingState, PageHeader, StatusBadge } from "../components/ui";
import { apiRequest, formatDateTimeShort } from "../services/api";

export const EventsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [eventType, setEventType] = useState("InventoryConsumed");
  const [entityId, setEntityId] = useState("MAT-001");
  const [qty, setQty] = useState("25");
  const [ingestFeedback, setIngestFeedback] = useState<string | null>(null);

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["events-stream"],
    queryFn: () => apiRequest<any>("/events"),
    refetchInterval: 8000,
  });

  const ingestMutation = useMutation({
    mutationFn: (payload: any) =>
      apiRequest("/events/ingest", { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: (res: any) => {
      setIngestFeedback(`Event ${res.event_id}: ${res.status} — ${res.summary || res.error || res.message}`);
      queryClient.invalidateQueries();
    },
  });

  const replayMutation = useMutation({
    mutationFn: ({ dlqId, raw }: { dlqId: number; raw: any }) => {
      const fixed = { ...raw, payload: { ...(raw.payload || {}), quantity: Math.abs(Number(raw.payload?.quantity || 25)) || 25 } };
      return apiRequest(`/events/dlq/${dlqId}/replay`, {
        method: "POST",
        body: JSON.stringify({ corrected_payload: fixed }),
      });
    },
    onSuccess: () => queryClient.invalidateQueries(),
  });

  if (isLoading) return <LoadingState label="Connecting to Redis Streams event ledger..." />;
  if (error) return <ErrorState message={(error as Error).message} onRetry={() => refetch()} />;

  const events = (data.events || []).filter(
    (e: any) => statusFilter === "ALL" || e.processing_status === statusFilter
  );
  const dlq = data.dead_letter_queue || [];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Live Event Streaming Engine"
        subtitle={`Backend: ${data.stream_health?.backend} • Idempotent processing, schema validation, Dead Letter Queue & replay`}
      />

      {/* Quick Event Publisher */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          ingestMutation.mutate({
            event_type: eventType,
            entity_id: entityId,
            source: "manual_stream_console",
            payload: { quantity: Number(qty), notes: "Published via Live Event Stream UI" },
          });
        }}
        className="panel p-4 flex flex-wrap items-end gap-3"
      >
        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Event Type</label>
          <select
            value={eventType}
            onChange={(e) => setEventType(e.target.value)}
            className="px-2.5 py-1.5 rounded bg-[#090E1B] border border-[#1B253B] text-xs text-white"
          >
            <option value="InventoryConsumed">InventoryConsumed</option>
            <option value="InventoryReceived">InventoryReceived</option>
            <option value="InventoryAdjusted">InventoryAdjusted</option>
          </select>
        </div>
        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Entity ID (e.g. MAT-001)</label>
          <input
            value={entityId}
            onChange={(e) => setEntityId(e.target.value)}
            className="px-2.5 py-1.5 rounded bg-[#090E1B] border border-[#1B253B] text-xs text-white font-mono"
          />
        </div>
        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Quantity (negative tests DLQ)</label>
          <input
            type="number"
            value={qty}
            onChange={(e) => setQty(e.target.value)}
            className="w-32 px-2.5 py-1.5 rounded bg-[#090E1B] border border-[#1B253B] text-xs text-white font-mono"
          />
        </div>
        <button
          type="submit"
          disabled={ingestMutation.isPending}
          className="px-3 py-1.5 rounded bg-blue-600 hover:bg-blue-500 text-xs font-semibold text-white flex items-center gap-1.5"
        >
          <Send className="h-3.5 w-3.5" /> Publish Event
        </button>
        {ingestFeedback && <div className="text-xs font-mono text-cyan-400">{ingestFeedback}</div>}
      </form>

      {/* Dead Letter Queue */}
      {dlq.length > 0 && (
        <div className="panel p-4 border-red-500/30 space-y-3">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-red-400">
            <Radio className="h-4 w-4" /> Dead Letter Queue ({dlq.length})
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-[#1B253B] text-[11px] uppercase text-slate-400">
                  <th className="py-2 px-3">Event ID</th>
                  <th className="py-2 px-3">Type</th>
                  <th className="py-2 px-3">Source</th>
                  <th className="py-2 px-3">Error Reason</th>
                  <th className="py-2 px-3">Status</th>
                  <th className="py-2 px-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1B253B]/70">
                {dlq.map((d: any) => (
                  <tr key={d.id}>
                    <td className="py-2 px-3 font-mono text-white">{d.event_id}</td>
                    <td className="py-2 px-3 font-mono text-slate-300">{d.event_type}</td>
                    <td className="py-2 px-3 text-slate-400">{d.source}</td>
                    <td className="py-2 px-3 text-red-300">{d.error_reason}</td>
                    <td className="py-2 px-3"><StatusBadge status={d.status} /></td>
                    <td className="py-2 px-3 text-right">
                      {d.status === "QUARANTINED" && (
                        <button
                          onClick={() => replayMutation.mutate({ dlqId: d.id, raw: d.raw_payload })}
                          className="px-2.5 py-1 rounded bg-cyan-600 hover:bg-cyan-500 text-[11px] font-semibold text-slate-950 inline-flex items-center gap-1"
                        >
                          <RotateCw className="h-3 w-3" /> Fix & Replay
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Filter & Event Ledger */}
      <div className="flex flex-wrap gap-1.5">
        {["ALL", "PROCESSED", "DUPLICATE", "FAILED", "REPLAYED"].map((st) => (
          <button
            key={st}
            onClick={() => setStatusFilter(st)}
            className={`px-2.5 py-1 rounded text-xs font-medium border ${
              statusFilter === st
                ? "bg-blue-600/20 border-blue-500 text-blue-300"
                : "bg-[#0D1322] border-[#1B253B] text-slate-400"
            }`}
          >
            {st}
          </button>
        ))}
      </div>

      <div className="panel overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-[#1B253B] bg-[#0A101E] text-[11px] uppercase tracking-wider text-slate-400">
                <th className="py-2.5 px-3">Event ID</th>
                <th className="py-2.5 px-3">Event Type</th>
                <th className="py-2.5 px-3">Entity</th>
                <th className="py-2.5 px-3">Timestamp</th>
                <th className="py-2.5 px-3">Status</th>
                <th className="py-2.5 px-3">Source</th>
                <th className="py-2.5 px-3">Error / Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1B253B]/70">
              {events.map((ev: any) => (
                <tr key={ev.id} className="hover:bg-[#121A2E]">
                  <td className="py-2 px-3 font-mono text-white">{ev.event_id}</td>
                  <td className="py-2 px-3 font-mono text-cyan-300">{ev.event_type}</td>
                  <td className="py-2 px-3 font-mono text-slate-200">{ev.entity_id}</td>
                  <td className="py-2 px-3 font-mono text-slate-400">{formatDateTimeShort(ev.event_timestamp)}</td>
                  <td className="py-2 px-3"><StatusBadge status={ev.processing_status} /></td>
                  <td className="py-2 px-3 text-slate-400">{ev.source}</td>
                  <td className="py-2 px-3 text-slate-400">{ev.error_message || "OK"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
