import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Gauge } from "lucide-react";
import { ErrorState, LoadingState, PageHeader, StatusBadge } from "../components/ui";
import { apiRequest } from "../services/api";

export const EvaluationPage: React.FC = () => {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["evaluation"],
    queryFn: () => apiRequest<any>("/dashboard/evaluation"),
  });

  if (isLoading) return <LoadingState label="Computing deterministic validation metrics..." />;
  if (error) return <ErrorState message={(error as Error).message} onRetry={() => refetch()} />;

  const m = data.metrics;
  const cards = [
    { label: "Total Issues Detected", value: m.issues_detected },
    { label: "Issues Resolved", value: m.issues_resolved },
    { label: "Stock-Out Prediction Accuracy", value: `${m.stock_out_prediction_accuracy_pct}%` },
    { label: "Order Risk Detection Accuracy", value: `${m.order_risk_detection_accuracy_pct}%` },
    { label: "CRD Prediction MAE", value: `${m.crd_prediction_mae_days} days` },
    { label: "Duplicate Events Safely Blocked", value: m.duplicate_events_safely_handled },
    { label: "Malformed Events Isolated (DLQ)", value: m.malformed_events_isolated },
    { label: "Recommendations Approved / Rejected", value: `${m.recommendations_approved} / ${m.recommendations_rejected}` },
    { label: "At-Risk Delays Flagged", value: m.potential_delays_flagged_orders },
    { label: "Avg Planner Response Time", value: `${m.avg_planner_response_time_mins} mins` },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title="System Evaluation & Validation Benchmarks"
        subtitle="Accuracy and reliability verification across labeled demo scenarios and live telemetry"
      />

      <div className="panel p-3.5 border-blue-500/30 text-xs text-blue-200 flex items-center gap-2">
        <Gauge className="h-4 w-4 text-cyan-400 shrink-0" />
        <span>{data.scope_note}</span>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        {cards.map((c) => (
          <div key={c.label} className="panel p-3.5">
            <div className="text-[11px] text-slate-400">{c.label}</div>
            <div className="text-xl font-bold font-mono text-cyan-400 mt-1.5">{c.value}</div>
          </div>
        ))}
      </div>

      <div className="panel overflow-hidden">
        <div className="p-3.5 border-b border-[#1B253B] text-xs font-semibold uppercase tracking-wider text-slate-300">
          Labeled Validation Scenario Suite
        </div>
        <table className="w-full text-left text-xs border-collapse">
          <thead>
            <tr className="border-b border-[#1B253B] bg-[#0A101E] text-[11px] uppercase text-slate-400">
              <th className="py-2.5 px-3">Scenario</th>
              <th className="py-2.5 px-3">Expected Outcome</th>
              <th className="py-2.5 px-3">Verification</th>
              <th className="py-2.5 px-3 text-right">Prediction Error</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#1B253B]/70">
            {data.benchmark_scenarios.map((b: any) => (
              <tr key={b.scenario}>
                <td className="py-2.5 px-3 text-white font-medium">{b.scenario}</td>
                <td className="py-2.5 px-3 font-mono text-slate-300">{b.expected}</td>
                <td className="py-2.5 px-3"><StatusBadge status={b.detected} /></td>
                <td className="py-2.5 px-3 text-right font-mono text-emerald-400">{b.error_days} days</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
