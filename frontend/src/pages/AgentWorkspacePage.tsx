import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  BarChart3,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Cpu,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  Send,
  ShieldCheck,
  Sliders,
  XCircle,
} from "lucide-react";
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

type WorkspaceTab = "workspace" | "activity" | "audit" | "evaluation";

export function AgentWorkspacePage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [tab, setTab] = useState<WorkspaceTab>("workspace");
  const [selectedTaskId, setSelectedTaskId] = useState<number | null>(null);
  const [feedback, setFeedback] = useState("");
  const [showExplain, setShowExplain] = useState(true);

  // Collaborative modification state
  const [modQty, setModQty] = useState<string>("");
  const [modSupplierId, setModSupplierId] = useState<string>("");
  const [modEta, setModEta] = useState<string>("");
  const [modReason, setModReason] = useState<string>("");
  const [confirmApproveOpen, setConfirmApproveOpen] = useState(false);

  // Task assignment form
  const [newTaskType, setNewTaskType] = useState("AMBIGUITY_RESOLVED_WORKFLOW");
  const [newMatCode, setNewMatCode] = useState("RM-102");
  const [newOrdCode, setNewOrdCode] = useState("ORD-1005");

  const canApprove = ["PROCUREMENT_MANAGER", "ADMIN"].includes(user?.role_name || "");

  const { data: roster } = useQuery({
    queryKey: ["agents-roster"],
    queryFn: () => apiFetch<any>("/api/agents"),
  });

  const { data: tasks, isLoading: tLoading } = useQuery({
    queryKey: ["agents-tasks"],
    queryFn: () => apiFetch<any[]>("/api/agents/tasks"),
  });

  const { data: activity } = useQuery({
    queryKey: ["agents-activity"],
    queryFn: () => apiFetch<any[]>("/api/agents/activity"),
    enabled: tab === "activity" || tab === "workspace",
  });

  const { data: auditLogs } = useQuery({
    queryKey: ["agents-audit"],
    queryFn: () => apiFetch<any[]>("/api/agents/audit"),
    enabled: tab === "audit",
  });

  const { data: metrics } = useQuery({
    queryKey: ["agents-metrics"],
    queryFn: () => apiFetch<any>("/api/agents/metrics"),
    enabled: tab === "evaluation",
  });

  const selectedTask = (tasks || []).find((t) => t.id === selectedTaskId) || (tasks || [])[0] || null;

  useEffect(() => {
    if (selectedTask?.proposed_action) {
      setModQty(String(selectedTask.proposed_action.proposed_qty || ""));
      setModSupplierId(String(selectedTask.proposed_action.supplier_id || ""));
      setModEta(String(selectedTask.proposed_action.expected_delivery_date || ""));
    }
  }, [selectedTask?.id, selectedTask?.proposed_action?.proposed_qty, selectedTask?.proposed_action?.supplier_id]);

  const createTaskMut = useMutation({
    mutationFn: (payload: any) =>
      apiFetch<any>("/api/agents/tasks", { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: (res) => {
      setSelectedTaskId(res.id);
      setFeedback(`Task ${res.task_code} created (${res.state}).`);
      void qc.invalidateQueries();
    },
    onError: (e: any) => setFeedback(e.message),
  });

  const controlMut = useMutation({
    mutationFn: ({ id, action, body }: { id: number; action: string; body?: any }) =>
      apiFetch<any>(`/api/agents/tasks/${id}/${action}`, {
        method: "POST",
        body: body ? JSON.stringify(body) : undefined,
      }),
    onSuccess: (res) => {
      setFeedback(`Task ${res.task_code} transitioned to ${res.state}.`);
      void qc.invalidateQueries();
    },
    onError: (e: any) => setFeedback(e.message),
  });

  const modifyMut = useMutation({
    mutationFn: () =>
      apiFetch<any>(`/api/agents/recommendations/${selectedTask.id}/modify`, {
        method: "POST",
        body: JSON.stringify({
          proposed_qty: modQty ? Number(modQty) : undefined,
          supplier_id: modSupplierId ? Number(modSupplierId) : undefined,
          expected_delivery_date: modEta || undefined,
          reason: modReason || "Collaborative human adjustment",
        }),
      }),
    onSuccess: (res) => {
      setFeedback(res.proposed_action?.modification_delta_summary || `Recalculated proposal for ${res.task_code}.`);
      setModReason("");
      void qc.invalidateQueries();
    },
    onError: (e: any) => setFeedback(e.message),
  });

  const approveMut = useMutation({
    mutationFn: () =>
      apiFetch<any>(`/api/agents/recommendations/${selectedTask.id}/approve`, {
        method: "POST",
        body: JSON.stringify({ confirmed: true, comment: "Approved in ClarityStock Agent Workspace" }),
      }),
    onSuccess: (res) => {
      setConfirmApproveOpen(false);
      setFeedback(`Approved! Created ${res.result_json?.po_number} and verified incoming stock.`);
      void qc.invalidateQueries();
    },
    onError: (e: any) => {
      setConfirmApproveOpen(false);
      setFeedback(e.message);
    },
  });

  const rejectMut = useMutation({
    mutationFn: () =>
      apiFetch<any>(`/api/agents/recommendations/${selectedTask.id}/reject`, {
        method: "POST",
        body: JSON.stringify({ reason: "Rejected by human reviewer in Agent Workspace" }),
      }),
    onSuccess: (res) => {
      setFeedback(`Recommendation for ${res.task_code} rejected.`);
      void qc.invalidateQueries();
    },
    onError: (e: any) => setFeedback(e.message),
  });

  if (tLoading) return <LoadingState label="Loading ClarityStock Agent Workspace..." />;

  return (
    <div className="space-y-5">
      <PageHeader
        title="ClarityStock Agent Workspace (HAI)"
        description="Observe live agent state transitions, inspect evidence, modify recommendations collaboratively, and control execution with human-in-the-loop authority."
      />

      {feedback && (
        <div className="rounded-lg border border-blue-200 bg-blue-50 px-4 py-2.5 text-xs font-medium text-blue-800 dark:border-blue-900 dark:bg-blue-950/40 dark:text-blue-300">
          {feedback}
        </div>
      )}

      {/* Agent Roster Overview */}
      <div className="grid gap-4 md:grid-cols-3">
        {(roster?.agents || []).map((ag: any) => (
          <Card key={ag.agent_name}>
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-2">
                <Bot className="h-4 w-4 text-blue-600" />
                <span className="text-xs font-semibold">{ag.agent_name}</span>
              </div>
              <StatusBadge status={ag.current_state} />
            </div>
            <p className="mt-1.5 text-[11px] text-slate-500">{ag.role}</p>
            <div className="mt-2 text-[11px] font-medium text-slate-700 dark:text-slate-300">
              Active Tasks: {ag.active_tasks}
            </div>
          </Card>
        ))}
      </div>

      {/* Navigation Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3 dark:border-slate-800">
        {[
          { key: "workspace", label: "Collaborative Workspace", icon: Sliders },
          { key: "activity", label: "Live Activity Monitor", icon: Activity },
          { key: "audit", label: "Agent Audit Trail", icon: ShieldCheck },
          { key: "evaluation", label: "HAI Benchmark & Metrics", icon: BarChart3 },
        ].map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.key}
              onClick={() => setTab(t.key as WorkspaceTab)}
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

      {tab === "workspace" && (
        <div className="grid gap-5 lg:grid-cols-12">
          {/* Left Column: Task Assignment & Active Task List */}
          <div className="space-y-4 lg:col-span-4">
            <Card title="Assign Structured Agent Task" subtitle="Launch a trackable backend investigation">
              <div className="space-y-2.5 text-xs">
                <select
                  value={newTaskType}
                  onChange={(e) => setNewTaskType(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-2 dark:border-slate-700 dark:bg-slate-900"
                >
                  <option value="AMBIGUITY_RESOLVED_WORKFLOW">Investigate Shortage & Propose PO</option>
                  <option value="AT_RISK_ORDERS">Identify Orders Likely to Miss CRD</option>
                  <option value="COMPARE_SUPPLIERS">Compare Suppliers for Material</option>
                  <option value="EXPLAIN_ORDER_RISK">Explain Order Delivery Risk</option>
                </select>
                <div className="grid grid-cols-2 gap-2">
                  <input
                    value={newMatCode}
                    onChange={(e) => setNewMatCode(e.target.value)}
                    placeholder="Material (e.g. RM-102)"
                    className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900"
                  />
                  <input
                    value={newOrdCode}
                    onChange={(e) => setNewOrdCode(e.target.value)}
                    placeholder="Order (e.g. ORD-1005)"
                    className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900"
                  />
                </div>
                <Button
                  size="sm"
                  className="w-full"
                  loading={createTaskMut.isPending}
                  onClick={() =>
                    createTaskMut.mutate({
                      task_type: newTaskType,
                      title: `${newTaskType.replace(/_/g, " ")} (${newMatCode || newOrdCode})`,
                      material_code: newMatCode || undefined,
                      order_code: newOrdCode || undefined,
                    })
                  }
                >
                  <Play className="h-3.5 w-3.5" /> Assign & Run Agent Task
                </Button>
              </div>
            </Card>

            <Card title="Active & Recent Agent Tasks" subtitle="Select a task to inspect, modify, or control">
              {!tasks?.length ? (
                <EmptyState title="No agent tasks yet" description="Assign a structured task above or resolve an ambiguity to start." />
              ) : (
                <div className="space-y-2 max-h-[420px] overflow-y-auto">
                  {tasks.map((t) => (
                    <button
                      key={t.id}
                      onClick={() => setSelectedTaskId(t.id)}
                      className={`w-full rounded-lg border p-3 text-left transition-colors ${
                        selectedTask?.id === t.id
                          ? "border-blue-500 bg-blue-50/50 dark:border-blue-600 dark:bg-blue-950/20"
                          : "border-slate-200 hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-800/50"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold">{t.task_code}</span>
                        <StatusBadge status={t.state} />
                      </div>
                      <div className="mt-1 text-xs font-medium text-slate-800 dark:text-slate-200 truncate">{t.title}</div>
                      <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-500">
                        <span>{t.agent_name}</span>
                        <span>{t.progress_pct}%</span>
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </Card>
          </div>

          {/* Right Column: Selected Task State, Controls, Collaborative Panel, Explanation */}
          <div className="space-y-4 lg:col-span-8">
            {!selectedTask ? (
              <Card title="Select or Assign a Task">
                <p className="text-xs text-slate-500">Choose an agent task on the left or assign a new one to begin human-agent collaboration.</p>
              </Card>
            ) : (
              <>
                {/* State Machine & Human-in-the-Loop Control Center */}
                <Card
                  title={`${selectedTask.task_code} — ${selectedTask.title}`}
                  subtitle={`Agent: ${selectedTask.agent_name} | Step: ${selectedTask.current_step || selectedTask.state}`}
                  action={<StatusBadge status={selectedTask.state} />}
                >
                  <div className="mb-3 h-2 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                    <div className="h-full bg-blue-600 transition-all duration-300" style={{ width: `${selectedTask.progress_pct}%` }} />
                  </div>

                  {/* Human Controls */}
                  <div className="flex flex-wrap gap-2">
                    {selectedTask.state !== "PAUSED" && !["COMPLETED", "FAILED"].includes(selectedTask.state) && (
                      <Button size="sm" variant="outline" onClick={() => controlMut.mutate({ id: selectedTask.id, action: "pause" })}>
                        <Pause className="h-3.5 w-3.5" /> Pause Agent
                      </Button>
                    )}
                    {selectedTask.state === "PAUSED" && (
                      <Button size="sm" variant="secondary" onClick={() => controlMut.mutate({ id: selectedTask.id, action: "resume" })}>
                        <Play className="h-3.5 w-3.5" /> Resume
                      </Button>
                    )}
                    {selectedTask.state === "FAILED" && (
                      <Button size="sm" variant="secondary" onClick={() => controlMut.mutate({ id: selectedTask.id, action: "retry" })}>
                        <RotateCcw className="h-3.5 w-3.5" /> Retry Task
                      </Button>
                    )}
                    {!["COMPLETED", "FAILED"].includes(selectedTask.state) && (
                      <>
                        <Button size="sm" variant="danger" onClick={() => controlMut.mutate({ id: selectedTask.id, action: "cancel" })}>
                          <XCircle className="h-3.5 w-3.5" /> Cancel
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => controlMut.mutate({ id: selectedTask.id, action: "escalate", body: { target_role: "PROCUREMENT_MANAGER" } })}
                        >
                          <Send className="h-3.5 w-3.5" /> Escalate to Procurement
                        </Button>
                      </>
                    )}
                  </div>
                </Card>

                {/* Collaborative Decision Panel */}
                {selectedTask.proposed_action && Object.keys(selectedTask.proposed_action).length > 0 && (
                  <Card
                    title="Collaborative Decision Panel"
                    subtitle="Modify proposed quantity, supplier, or delivery date — backend recalculates projected stock & coverage before approval"
                  >
                    <div className="grid gap-3 sm:grid-cols-3 text-xs">
                      <div>
                        <label className="block text-[11px] font-medium text-slate-500 mb-1">
                          Proposed Qty ({selectedTask.proposed_action.unit})
                        </label>
                        <input
                          type="number"
                          min={1}
                          value={modQty}
                          onChange={(e) => setModQty(e.target.value)}
                          disabled={["COMPLETED", "FAILED"].includes(selectedTask.state)}
                          className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] font-medium text-slate-500 mb-1">Supplier</label>
                        <select
                          value={modSupplierId}
                          onChange={(e) => setModSupplierId(e.target.value)}
                          disabled={["COMPLETED", "FAILED"].includes(selectedTask.state)}
                          className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900"
                        >
                          {(selectedTask.evidence_json?.suppliers || []).map((s: any) => (
                            <option key={s.supplier_id} value={s.supplier_id}>
                              {s.supplier_name} ({s.lead_time_days}d | {s.on_time_delivery_rate ?? "N/A"}% OTD)
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className="block text-[11px] font-medium text-slate-500 mb-1">Target Delivery Date</label>
                        <input
                          type="date"
                          value={modEta}
                          onChange={(e) => setModEta(e.target.value)}
                          disabled={["COMPLETED", "FAILED"].includes(selectedTask.state)}
                          className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900"
                        />
                      </div>
                    </div>

                    <div className="mt-3 grid gap-2 rounded-lg bg-slate-50 p-3 text-xs dark:bg-slate-800/60 sm:grid-cols-3">
                      <div>Projected Net After Receipt: <strong>{selectedTask.proposed_action.projected_net_after_receipt} {selectedTask.proposed_action.unit}</strong></div>
                      <div>Estimated Cost: <strong>${selectedTask.proposed_action.estimated_total_cost?.toLocaleString()}</strong></div>
                      <div>Orders Covered: <strong>{selectedTask.proposed_action.orders_covered_count}</strong></div>
                    </div>

                    {selectedTask.proposed_action.modification_delta_summary && (
                      <div className="mt-2 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] text-amber-800 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-300">
                        {selectedTask.proposed_action.modification_delta_summary}
                      </div>
                    )}

                    {!["COMPLETED", "FAILED"].includes(selectedTask.state) && (
                      <div className="mt-4 flex flex-wrap items-center gap-2">
                        <Button size="sm" variant="outline" loading={modifyMut.isPending} onClick={() => modifyMut.mutate()}>
                          <RefreshCw className="h-3.5 w-3.5" /> Recalculate Impact
                        </Button>
                        {canApprove ? (
                          <Button size="sm" variant="success" onClick={() => setConfirmApproveOpen(true)}>
                            <CheckCircle2 className="h-3.5 w-3.5" /> Approve & Create Purchase Order
                          </Button>
                        ) : (
                          <span className="text-[11px] text-amber-600">
                            Procurement Manager / Admin role required to approve PO creation (use Escalate above).
                          </span>
                        )}
                        <Button size="sm" variant="danger" loading={rejectMut.isPending} onClick={() => rejectMut.mutate()}>
                          Reject
                        </Button>
                      </div>
                    )}

                    {selectedTask.result_json?.po_number && (
                      <div className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/30 dark:text-emerald-300">
                        Verified Execution: Created <strong>{selectedTask.result_json.po_number}</strong> for {selectedTask.result_json.approved_qty} units. Confirmed incoming stock updated to {selectedTask.result_json.verified_confirmed_incoming}.
                      </div>
                    )}
                  </Card>
                )}

                {/* Explainable Decision Panel */}
                {selectedTask.explanation_json && Object.keys(selectedTask.explanation_json).length > 0 && (
                  <Card
                    title="Explainable Agent Decision"
                    subtitle="Verified database evidence, calculations, assumptions, and accept/reject impact"
                    action={
                      <button onClick={() => setShowExplain((v) => !v)} className="text-xs text-blue-600 flex items-center gap-1">
                        {showExplain ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                        {showExplain ? "Collapse" : "Expand"}
                      </button>
                    }
                  >
                    {showExplain && (
                      <div className="space-y-2.5 text-xs">
                        <div><strong>What Was Detected:</strong> {selectedTask.explanation_json.what_detected}</div>
                        <div><strong>Why:</strong> {selectedTask.explanation_json.why_detected}</div>
                        <div><strong>Calculations Performed:</strong> {(selectedTask.explanation_json.calculations_performed || []).join(" | ")}</div>
                        <div><strong>Affected Orders:</strong> {(selectedTask.explanation_json.affected_orders || []).join(", ") || "None"}</div>
                        <div><strong>If Accepted:</strong> {selectedTask.explanation_json.if_accepted}</div>
                        <div><strong>If Rejected:</strong> {selectedTask.explanation_json.if_rejected}</div>
                      </div>
                    )}
                  </Card>
                )}

                {/* State Transition History */}
                <Card title="State Machine Transition History" subtitle="Immutable timestamped lifecycle transitions">
                  <div className="space-y-2 max-h-56 overflow-y-auto text-xs">
                    {(selectedTask.transitions || []).map((tr: any) => (
                      <div key={tr.id} className="flex items-center justify-between gap-2 border-b border-slate-100 pb-1.5 dark:border-slate-800">
                        <div className="flex items-center gap-1.5">
                          <StatusBadge status={tr.from_state} />
                          <ArrowRight className="h-3 w-3 text-slate-400" />
                          <StatusBadge status={tr.to_state} />
                          <span className="text-slate-600 dark:text-slate-300 ml-1">{tr.reason}</span>
                        </div>
                        <span className="text-[11px] text-slate-400 shrink-0">{tr.triggered_by}</span>
                      </div>
                    ))}
                  </div>
                </Card>
              </>
            )}
          </div>
        </div>
      )}

      {tab === "activity" && (
        <Card title="Live Agent Activity Monitor" subtitle="Real-time backend state transitions across all agent tasks">
          <div className="space-y-2 text-xs">
            {(activity || []).map((a) => (
              <div key={a.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 p-3 dark:border-slate-800">
                <div className="flex items-center gap-2">
                  <Cpu className="h-4 w-4 text-blue-600" />
                  <span className="font-semibold">{a.task_code}</span>
                  <span className="text-slate-500">({a.agent_name})</span>
                  <StatusBadge status={a.from_state} />
                  <ArrowRight className="h-3 w-3 text-slate-400" />
                  <StatusBadge status={a.to_state} />
                  <span>{a.reason}</span>
                </div>
                <span className="text-[11px] text-slate-400">{new Date(a.created_at).toLocaleString()}</span>
              </div>
            ))}
          </div>
        </Card>
      )}

      {tab === "audit" && (
        <Card title="Human-Agent Audit Trail" subtitle="Every ambiguity validation, proposal modification, approval, rejection, and task control">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                <tr>
                  <th className="py-2 pr-3">Action</th>
                  <th className="py-2 pr-3">Entity</th>
                  <th className="py-2 pr-3">User</th>
                  <th className="py-2 pr-3">Role</th>
                  <th className="py-2 pr-3">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {(auditLogs || []).map((l) => (
                  <tr key={l.id}>
                    <td className="py-2 pr-3 font-semibold">{l.action}</td>
                    <td className="py-2 pr-3">{l.entity_type} ({l.entity_id || "-"})</td>
                    <td className="py-2 pr-3">{l.user_email}</td>
                    <td className="py-2 pr-3">{l.user_role}</td>
                    <td className="py-2 pr-3 text-slate-500">{new Date(l.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {tab === "evaluation" && metrics && (
        <div className="space-y-4">
          <Card title="HAI Evaluation: Baseline Chatbot vs. ClarityStock Agent Workspace" subtitle="Measured from controlled test protocol runs stored in the database">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                <tr>
                  <th className="py-2 pr-3">Metric</th>
                  <th className="py-2 pr-3">Baseline: Conventional Chatbot (n={metrics.baseline_chatbot.count})</th>
                  <th className="py-2 pr-3">Proposed: Agent Workspace (n={metrics.agent_workspace.count})</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                <tr><td className="py-2 font-medium">Task Completion Rate</td><td>{metrics.baseline_chatbot.completion_rate_pct}%</td><td className="font-semibold text-emerald-700 dark:text-emerald-400">{metrics.agent_workspace.completion_rate_pct}%</td></tr>
                <tr><td className="py-2 font-medium">Avg Completion Time</td><td>{metrics.baseline_chatbot.avg_time_sec}s</td><td className="font-semibold text-emerald-700 dark:text-emerald-400">{metrics.agent_workspace.avg_time_sec}s</td></tr>
                <tr><td className="py-2 font-medium">Avg User Interactions</td><td>{metrics.baseline_chatbot.avg_interactions}</td><td className="font-semibold text-emerald-700 dark:text-emerald-400">{metrics.agent_workspace.avg_interactions}</td></tr>
                <tr><td className="py-2 font-medium">Decision Accuracy</td><td>{metrics.baseline_chatbot.accuracy_pct}%</td><td className="font-semibold text-emerald-700 dark:text-emerald-400">{metrics.agent_workspace.accuracy_pct}%</td></tr>
                <tr><td className="py-2 font-medium">User-Reported Trust (1-5)</td><td>{metrics.baseline_chatbot.avg_trust}</td><td className="font-semibold text-emerald-700 dark:text-emerald-400">{metrics.agent_workspace.avg_trust}</td></tr>
                <tr><td className="py-2 font-medium">Perceived Control (1-5)</td><td>{metrics.baseline_chatbot.avg_control}</td><td className="font-semibold text-emerald-700 dark:text-emerald-400">{metrics.agent_workspace.avg_control}</td></tr>
                <tr><td className="py-2 font-medium">User Effort (1-5, lower is better)</td><td>{metrics.baseline_chatbot.avg_effort}</td><td className="font-semibold text-emerald-700 dark:text-emerald-400">{metrics.agent_workspace.avg_effort}</td></tr>
                <tr><td className="py-2 font-medium">Error Recovery Rate</td><td>{metrics.baseline_chatbot.recovery_rate_pct}%</td><td className="font-semibold text-emerald-700 dark:text-emerald-400">{metrics.agent_workspace.recovery_rate_pct}%</td></tr>
              </tbody>
            </table>
          </Card>
        </div>
      )}

      <ConfirmModal
        open={confirmApproveOpen}
        title="Approve & Create Purchase Order?"
        description={`This will create a confirmed Purchase Order for ${modQty} ${selectedTask?.proposed_action?.unit || "units"} of ${selectedTask?.proposed_action?.material_code || ""} and update confirmed incoming inventory.`}
        confirmLabel="Approve & Create PO"
        variant="success"
        loading={approveMut.isPending}
        onClose={() => setConfirmApproveOpen(false)}
        onConfirm={() => approveMut.mutate()}
      />
    </div>
  );
}
