import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bot,
  CheckCircle2,
  Cpu,
  Factory,
  GitCompareArrows,
  Play,
  RefreshCw,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";
import {
  Button,
  Card,
  ConfirmModal,
  EmptyState,
  LoadingState,
  PageHeader,
  StatusBadge,
} from "../components/ui/DesignSystem";

type TabKey = "stockouts" | "anomalies" | "suppliers" | "milp" | "agent" | "evaluation";

export function PredictiveIntelligencePage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [tab, setTab] = useState<TabKey>("stockouts");
  const [selectedMat, setSelectedMat] = useState<string>("RM-102");
  const [feedback, setFeedback] = useState<string>("");
  const [confirmMilpOpen, setConfirmMilpOpen] = useState(false);

  const canManage = ["INVENTORY_PLANNER", "OPERATIONS_MANAGER", "ADMIN"].includes(user?.role_name || "");
  const canExecuteAlloc = ["INVENTORY_PLANNER", "ADMIN"].includes(user?.role_name || "");

  const { data: stockouts, isLoading: sLoading } = useQuery({
    queryKey: ["predictive-stockouts"],
    queryFn: () => apiFetch<any[]>("/api/predictive/stockouts"),
  });

  const { data: forecastDetail } = useQuery({
    queryKey: ["predictive-forecast", selectedMat],
    queryFn: () => apiFetch<any>(`/api/predictive/forecasts/${selectedMat}`),
    enabled: Boolean(selectedMat) && tab === "stockouts",
  });

  const { data: anomalies } = useQuery({
    queryKey: ["predictive-anomalies"],
    queryFn: () => apiFetch<any[]>("/api/predictive/anomalies"),
    enabled: tab === "anomalies",
  });

  const { data: supplierRisk } = useQuery({
    queryKey: ["predictive-supplier-risk"],
    queryFn: () => apiFetch<any>("/api/predictive/supplier-risk"),
    enabled: tab === "suppliers",
  });

  const { data: milpCompare } = useQuery({
    queryKey: ["predictive-milp-compare"],
    queryFn: () => apiFetch<any>("/api/predictive/allocation/compare"),
    enabled: tab === "milp",
  });

  const { data: agentData } = useQuery({
    queryKey: ["predictive-agent-decisions"],
    queryFn: () => apiFetch<any>("/api/predictive/agent/decisions"),
    enabled: tab === "agent",
  });

  const { data: evalData } = useQuery({
    queryKey: ["predictive-evaluation"],
    queryFn: () => apiFetch<any>("/api/predictive/evaluation"),
    enabled: tab === "evaluation",
  });

  const refreshStockoutsMut = useMutation({
    mutationFn: () => apiFetch<any>("/api/predictive/stockouts/refresh", { method: "POST" }),
    onSuccess: (res) => {
      setFeedback(`Refreshed demand forecasts and stock-out predictions for ${res.refreshed} materials.`);
      void qc.invalidateQueries();
    },
    onError: (e: any) => setFeedback(e.message),
  });

  const scanAnomaliesMut = useMutation({
    mutationFn: () => apiFetch<any>("/api/predictive/anomalies/scan", { method: "POST" }),
    onSuccess: (res) => {
      setFeedback(`Demand anomaly scan complete: ${res.detected_count} active spike(s) detected.`);
      void qc.invalidateQueries();
    },
    onError: (e: any) => setFeedback(e.message),
  });

  const runAgentMut = useMutation({
    mutationFn: () => apiFetch<any>("/api/predictive/agent/run", { method: "POST" }),
    onSuccess: (res) => {
      setFeedback(
        `Decision Agent cycle ${res.cycle_id} complete: ${res.decisions_generated} decision(s), ${res.recommendations_created} new recommendation(s), ${res.alerts_created} alert(s).`
      );
      void qc.invalidateQueries();
    },
    onError: (e: any) => setFeedback(e.message),
  });

  const execMilpMut = useMutation({
    mutationFn: () =>
      apiFetch<any>("/api/predictive/allocation/milp", {
        method: "POST",
        body: JSON.stringify({ simulate: false }),
      }),
    onSuccess: (res) => {
      setConfirmMilpOpen(false);
      setFeedback(`MILP Optimized Allocation committed: ${res.fully_allocated_orders} orders fully supported.`);
      void qc.invalidateQueries();
    },
    onError: (e: any) => {
      setConfirmMilpOpen(false);
      setFeedback(e.message);
    },
  });

  if (sLoading) return <LoadingState label="Loading predictive intelligence..." />;

  const chartData = [
    ...(forecastDetail?.historical_series || []).slice(-14).map((p: any) => ({
      date: p.date.slice(5),
      actual: p.actual_qty,
      forecast: null,
    })),
    ...(forecastDetail?.forecast_series || []).map((p: any) => ({
      date: p.date.slice(5),
      actual: null,
      forecast: p.forecast_qty,
    })),
  ];

  const tabs: Array<{ key: TabKey; label: string; icon: React.ElementType }> = [
    { key: "stockouts", label: "Stock-Out Forecasts", icon: TrendingUp },
    { key: "anomalies", label: "Demand Spikes", icon: Activity },
    { key: "suppliers", label: "Supplier ML Risk", icon: Factory },
    { key: "milp", label: "MILP vs CRD Optimizer", icon: GitCompareArrows },
    { key: "agent", label: "Background Agent", icon: Cpu },
    { key: "evaluation", label: "Measurable Outcomes", icon: BarChart3 },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Predictive & Decision Intelligence"
        description="Time-series demand forecasting, stock-out countdowns, anomaly detection, ML supplier risk, MILP optimization, and autonomous agent decisions."
        actions={
          canManage && (
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="outline" loading={refreshStockoutsMut.isPending} onClick={() => refreshStockoutsMut.mutate()}>
                <RefreshCw className="h-3.5 w-3.5" /> Refresh Forecasts
              </Button>
              <Button size="sm" loading={runAgentMut.isPending} onClick={() => runAgentMut.mutate()}>
                <Play className="h-3.5 w-3.5" /> Run Decision Agent
              </Button>
            </div>
          )
        }
      />

      {feedback && (
        <div className="rounded-lg border border-blue-200 bg-blue-50 px-4 py-2.5 text-xs font-medium text-blue-800 dark:border-blue-900 dark:bg-blue-950/40 dark:text-blue-300">
          {feedback}
        </div>
      )}

      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3 dark:border-slate-800">
        {tabs.map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.key}
              onClick={() => setTab(t.key)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                tab === t.key
                  ? "bg-[#172554] text-white"
                  : "bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      {tab === "stockouts" && (
        <div className="space-y-5">
          <Card
            title={`Demand Forecast vs. Historical Consumption — ${selectedMat}`}
            subtitle={forecastDetail?.stockout_prediction?.confidence_label || "Click any material row below to inspect its forecast"}
          >
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Area type="monotone" dataKey="actual" name="Historical Consumption" stroke="#172554" fill="#dbeafe" />
                  <Area type="monotone" dataKey="forecast" name="14-Day Forecast" stroke="#2563EB" fill="#eff6ff" strokeDasharray="4 4" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
            {forecastDetail?.model_evaluations?.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-3 text-xs text-slate-600 dark:text-slate-400">
                {forecastDetail.model_evaluations.map((e: any) => (
                  <span key={e.model_name} className={`rounded-md border px-2.5 py-1 ${e.is_best_model ? "border-emerald-300 bg-emerald-50 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300" : "border-slate-200 dark:border-slate-700"}`}>
                    {e.model_name}: MAE {e.mae} | RMSE {e.rmse} {e.is_best_model ? "(Selected)" : ""}
                  </span>
                ))}
              </div>
            )}
          </Card>

          <Card title="Stock-Out Prediction Engine" subtitle="Net Availability = On-hand + Confirmed Incoming - Allocated (unconfirmed POs excluded)">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                  <tr>
                    <th className="py-2 pr-3">Material</th>
                    <th className="py-2 pr-3">Net Avail</th>
                    <th className="py-2 pr-3">Daily Demand</th>
                    <th className="py-2 pr-3">Days Left</th>
                    <th className="py-2 pr-3">Stock-Out Date</th>
                    <th className="py-2 pr-3">Lead Time</th>
                    <th className="py-2 pr-3">Latest Safe Procure</th>
                    <th className="py-2 pr-3">Expected Shortage</th>
                    <th className="py-2 pr-3">Risk</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {(stockouts || []).map((s) => (
                    <tr
                      key={s.material_code}
                      onClick={() => setSelectedMat(s.material_code)}
                      className={`cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/50 ${selectedMat === s.material_code ? "bg-blue-50/50 dark:bg-blue-950/20" : ""}`}
                    >
                      <td className="py-2.5 pr-3 font-medium">
                        {s.material_code} <span className="text-slate-500 font-normal">({s.material_name})</span>
                      </td>
                      <td className="py-2.5 pr-3">{s.current_net_availability} {s.unit}</td>
                      <td className="py-2.5 pr-3">{s.forecast_daily_demand}/day</td>
                      <td className="py-2.5 pr-3 font-semibold">{s.days_remaining ?? "—"}d</td>
                      <td className="py-2.5 pr-3">{s.expected_stockout_date || "—"}</td>
                      <td className="py-2.5 pr-3">{s.supplier_lead_time_days}d</td>
                      <td className="py-2.5 pr-3">{s.latest_safe_procurement_date || "—"}</td>
                      <td className="py-2.5 pr-3">{s.expected_shortage_qty} {s.unit}</td>
                      <td className="py-2.5 pr-3"><StatusBadge status={s.risk_level} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}

      {tab === "anomalies" && (
        <Card
          title="Demand Spike & Anomaly Detection"
          subtitle="Rolling Z-score baseline + IsolationForest multivariate corroboration + short-term order concentration"
          action={
            canManage && (
              <Button size="sm" variant="outline" loading={scanAnomaliesMut.isPending} onClick={() => scanAnomaliesMut.mutate()}>
                <Activity className="h-3.5 w-3.5" /> Scan Demand Spikes
              </Button>
            )
          }
        >
          {!anomalies?.length ? (
            <EmptyState title="No active demand anomalies" description="All materials are within normal historical consumption baselines." />
          ) : (
            <div className="space-y-3">
              {anomalies.map((a) => (
                <div key={a.anomaly_code} className="rounded-lg border border-slate-200 p-4 dark:border-slate-800">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <AlertTriangle className="h-4 w-4 text-amber-600" />
                      <span className="text-sm font-semibold">{a.material_code} — {a.material_name}</span>
                      <StatusBadge status={a.severity} />
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-mono dark:bg-slate-800">{a.detection_method}</span>
                    </div>
                    <span className="text-xs font-semibold text-red-600">+{a.deviation_pct}% (z={a.z_score})</span>
                  </div>
                  <p className="mt-1.5 text-xs text-slate-600 dark:text-slate-400">{a.description}</p>
                  <div className="mt-2 flex flex-wrap gap-4 text-[11px] text-slate-500">
                    <span>Baseline: {a.baseline_daily_demand} {a.unit}/day</span>
                    <span>Observed: {a.observed_daily_demand} {a.unit}/day</span>
                    <span>Affected Orders: {a.affected_orders?.join(", ") || "None"}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {tab === "suppliers" && (
        <div className="space-y-4">
          {supplierRisk?.model_metadata && (
            <Card title="Supplier Delay ML Model Metadata" subtitle="Chronologically validated LogisticRegression classifier (separate from order-level CRD risk)">
              <div className="grid grid-cols-2 gap-4 text-xs sm:grid-cols-4">
                <div><span className="text-slate-500">Model:</span> <span className="font-semibold">{supplierRisk.model_metadata.model_name} ({supplierRisk.model_metadata.version})</span></div>
                <div><span className="text-slate-500">Status:</span> <StatusBadge status={supplierRisk.model_metadata.status} /></div>
                <div><span className="text-slate-500">Training Size:</span> <span className="font-semibold">{supplierRisk.model_metadata.training_size} deliveries</span></div>
                <div>
                  <span className="text-slate-500">Holdout Metrics:</span>{" "}
                  <span className="font-semibold">
                    {supplierRisk.model_metadata.metrics?.f1 !== undefined
                      ? `F1 ${supplierRisk.model_metadata.metrics.f1} | Prec ${supplierRisk.model_metadata.metrics.precision} | Rec ${supplierRisk.model_metadata.metrics.recall}`
                      : supplierRisk.model_metadata.fallback_reason || "N/A"}
                  </span>
                </div>
              </div>
            </Card>
          )}
          <Card title="Supplier Reliability & Delay Predictions">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                  <tr>
                    <th className="py-2 pr-3">Supplier</th>
                    <th className="py-2 pr-3">Lead Time</th>
                    <th className="py-2 pr-3">On-Time Rate</th>
                    <th className="py-2 pr-3">Delay Prob</th>
                    <th className="py-2 pr-3">Expected Delay</th>
                    <th className="py-2 pr-3">Reliability Score</th>
                    <th className="py-2 pr-3">Prediction Mode</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {(supplierRisk?.suppliers || []).map((s: any) => (
                    <tr key={s.supplier_code}>
                      <td className="py-2.5 pr-3 font-medium">{s.supplier_code} — {s.supplier_name}</td>
                      <td className="py-2.5 pr-3">{s.standard_lead_time_days}d</td>
                      <td className="py-2.5 pr-3">{s.on_time_delivery_rate !== null ? `${s.on_time_delivery_rate}%` : "No history"}</td>
                      <td className="py-2.5 pr-3 font-semibold">{s.delay_probability !== null ? `${Math.round(s.delay_probability * 100)}%` : "—"}</td>
                      <td className="py-2.5 pr-3">{s.expected_delay_days}d</td>
                      <td className="py-2.5 pr-3">{s.reliability_score}/100</td>
                      <td className="py-2.5 pr-3 text-slate-500">{s.prediction_mode}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}

      {tab === "milp" && milpCompare && (
        <div className="space-y-4">
          <div className="grid gap-4 md:grid-cols-2">
            <Card title="Default: CRD-First Deterministic Policy" subtitle={milpCompare.crd_first.policy_name}>
              <div className="space-y-1.5 text-xs">
                <div>Fully Supported Orders: <strong>{milpCompare.crd_first.fully_allocated_orders}</strong></div>
                <div>Partial Orders: <strong>{milpCompare.crd_first.partial_orders}</strong></div>
                <div>Unallocated Orders: <strong>{milpCompare.crd_first.unallocated_orders}</strong></div>
                <div>Total Unfulfilled Qty: <strong>{milpCompare.crd_first.total_unfulfilled_qty}</strong></div>
              </div>
            </Card>
            <Card
              title="Optional: MILP Multi-Constraint Optimizer"
              subtitle={`${milpCompare.milp_optimized.policy_name} (${milpCompare.milp_optimized.solver_status})`}
              action={
                canExecuteAlloc && (
                  <Button size="sm" onClick={() => setConfirmMilpOpen(true)}>
                    <ShieldCheck className="h-3.5 w-3.5" /> Execute MILP Allocation
                  </Button>
                )
              }
            >
              <div className="space-y-1.5 text-xs">
                <div>Fully Supported Orders: <strong>{milpCompare.milp_optimized.fully_allocated_orders}</strong> (Delta: {milpCompare.delta_fully_supported_orders >= 0 ? "+" : ""}{milpCompare.delta_fully_supported_orders})</div>
                <div>Partial Orders: <strong>{milpCompare.milp_optimized.partial_orders}</strong></div>
                <div>Unallocated Orders: <strong>{milpCompare.milp_optimized.unallocated_orders}</strong></div>
                <div>Total Unfulfilled Qty: <strong>{milpCompare.milp_optimized.total_unfulfilled_qty}</strong> (Delta: {milpCompare.delta_unfulfilled_qty})</div>
              </div>
            </Card>
          </div>
          <Card title="Order-Level Scenario Differences" subtitle="Non-mutating comparison; default CRD-first remains active unless explicitly executed">
            {!milpCompare.order_differences?.length ? (
              <p className="text-xs text-slate-500">Both CRD-First and MILP produce identical order allocation statuses for current supply.</p>
            ) : (
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                    <th className="py-2">Order</th>
                    <th className="py-2">CRD-First Status</th>
                    <th className="py-2">MILP Proposed Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {milpCompare.order_differences.map((d: any) => (
                    <tr key={d.order_code}>
                      <td className="py-2 font-medium">{d.order_code}</td>
                      <td className="py-2"><StatusBadge status={d.crd_first_status} /></td>
                      <td className="py-2"><StatusBadge status={d.milp_status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>
        </div>
      )}

      {tab === "agent" && (
        <Card title="Autonomous Background Decision Agent Log" subtitle="Scheduled & event-triggered operational decisions (never creates POs without human approval)">
          <div className="space-y-3">
            {(agentData?.decisions || []).map((d: any) => (
              <div key={d.decision_code} className="rounded-lg border border-slate-200 p-3.5 dark:border-slate-800">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Bot className="h-4 w-4 text-blue-600" />
                    <span className="text-xs font-semibold">{d.decision_code}</span>
                    <StatusBadge status={d.severity} />
                    <StatusBadge status={d.status} />
                  </div>
                  <span className="text-[11px] text-slate-500">Cycle: {d.cycle_id} | Trigger: {d.trigger_event_id || "scheduled"}</span>
                </div>
                <p className="mt-1.5 text-xs text-slate-700 dark:text-slate-300">{d.summary}</p>
              </div>
            ))}
          </div>
        </Card>
      )}

      {tab === "evaluation" && evalData && (
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card title="Forecast Accuracy">
              <div className="text-lg font-bold">{evalData.forecast_metrics.avg_mae ?? "—"} MAE</div>
              <div className="text-xs text-slate-500">RMSE: {evalData.forecast_metrics.avg_rmse ?? "—"} ({evalData.forecast_metrics.evaluated_materials} materials)</div>
            </Card>
            <Card title="Supplier Delay ML">
              <div className="text-lg font-bold">{evalData.supplier_ml_metrics.metrics?.f1 ?? "Fallback"} F1</div>
              <div className="text-xs text-slate-500">ROC-AUC: {evalData.supplier_ml_metrics.metrics?.roc_auc ?? "—"} (n={evalData.supplier_ml_metrics.training_size})</div>
            </Card>
            <Card title="Event Reliability">
              <div className="text-lg font-bold">{evalData.event_reliability.duplicates_blocked} Blocked</div>
              <div className="text-xs text-slate-500">DLQ: {evalData.event_reliability.dead_letter_queue_count} | Replayed: {evalData.event_reliability.events_replayed}</div>
            </Card>
            <Card title="Operational Outcomes">
              <div className="text-lg font-bold">{evalData.operational_outcomes.projected_on_time_delivery_pct}% OTD</div>
              <div className="text-xs text-slate-500">Late: {evalData.operational_outcomes.projected_late_orders} | Urgent Stockouts: {evalData.operational_outcomes.urgent_stockout_materials}</div>
            </Card>
          </div>
          <Card title="Baseline vs. ClarityStock AI 2.0 Comparison" subtitle="Measured operational capabilities from live database state">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                  <th className="py-2 pr-3">Dimension</th>
                  <th className="py-2 pr-3">Baseline System</th>
                  <th className="py-2 pr-3">ClarityStock AI 2.0</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {evalData.baseline_vs_intelligent.map((row: any) => (
                  <tr key={row.dimension}>
                    <td className="py-2.5 pr-3 font-semibold">{row.dimension}</td>
                    <td className="py-2.5 pr-3 text-slate-500">{row.baseline_system}</td>
                    <td className="py-2.5 pr-3 font-medium text-emerald-700 dark:text-emerald-400">{row.claritystock_2_0}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        </div>
      )}

      <ConfirmModal
        open={confirmMilpOpen}
        title="Commit MILP Optimized Allocation?"
        description="This will atomically update active material allocations using the MILP full-order completion optimizer instead of the default CRD-first policy."
        confirmLabel="Execute MILP Allocation"
        loading={execMilpMut.isPending}
        onClose={() => setConfirmMilpOpen(false)}
        onConfirm={() => execMilpMut.mutate()}
      />
    </div>
  );
}
