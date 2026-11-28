import React, { useState, useMemo } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  Boxes,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  ExternalLink,
  Eye,
  Factory,
  FileCheck2,
  FilePlus2,
  Filter,
  HelpCircle,
  Layers,
  Lightbulb,
  Package,
  Play,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Truck,
  X,
  XCircle,
} from "lucide-react";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";
import {
  Button,
  Card,
  ConfirmModal,
  LoadingState,
  PageHeader,
  StatusBadge,
} from "../components/ui/DesignSystem";

const CATEGORY_META: Record<string, { icon: React.ElementType; color: string; bgColor: string }> = {
  "Reorder Material": { icon: Boxes, color: "text-blue-600", bgColor: "bg-blue-50 dark:bg-blue-950/60" },
  "Expedite Supplier Delivery": { icon: Truck, color: "text-purple-600", bgColor: "bg-purple-50 dark:bg-purple-950/60" },
  "Reallocate Inventory": { icon: Layers, color: "text-amber-600", bgColor: "bg-amber-50 dark:bg-amber-950/60" },
  "Review Customer Order": { icon: Clock, color: "text-emerald-600", bgColor: "bg-emerald-50 dark:bg-emerald-950/60" },
  "Investigate Data Feed": { icon: ShieldAlert, color: "text-rose-600", bgColor: "bg-rose-50 dark:bg-rose-950/60" },
  "Increase Safety Stock": { icon: ShieldCheck, color: "text-cyan-600", bgColor: "bg-cyan-50 dark:cyan-950/60" },
};

export function RecommendationsPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [category, setCategory] = useState("ALL");
  const [statusView, setStatusView] = useState<"ACTIVE" | "IN_PROGRESS" | "CLOSED" | "ALL">("ACTIVE");
  const [searchTerm, setSearchTerm] = useState("");
  const [expandedId, setExpandedId] = useState<number | null>(null);

  // Modals state
  const [simulationModalRecId, setSimulationModalRecId] = useState<number | null>(null);
  const [proposalModalRecId, setProposalModalRecId] = useState<number | null>(null);
  const [resolveModalRecId, setResolveModalRecId] = useState<number | null>(null);
  const [dismissModal, setDismissModal] = useState<any | null>(null);
  const [selectedEvidence, setSelectedEvidence] = useState<any | null>(null);
  const [feedback, setFeedback] = useState("");

  // Create Proposal Form State
  const [selectedSupplierId, setSelectedSupplierId] = useState<number | null>(null);
  const [proposedQty, setProposedQty] = useState<number>(0);
  const [proposalReason, setProposalReason] = useState<string>("");
  const [createdProposalResult, setCreatedProposalResult] = useState<any | null>(null);

  // Manual Override Resolve State
  const [overrideActive, setOverrideActive] = useState<boolean>(false);
  const [overrideReason, setOverrideReason] = useState<string>("");
  const [overrideEvidence, setOverrideEvidence] = useState<string>("");

  // Queries
  const { data: recs, isLoading } = useQuery({
    queryKey: ["recommendations", category],
    queryFn: () => apiFetch<any[]>(`/api/recommendations?category=${encodeURIComponent(category)}`),
  });

  // Query shortage data when proposal modal opens
  const { data: shortageData, isLoading: shortageLoading } = useQuery({
    queryKey: ["rec-shortage", proposalModalRecId],
    queryFn: () => apiFetch<any>(`/api/recommendations/${proposalModalRecId}/shortage`),
    enabled: Boolean(proposalModalRecId),
  });

  // Query simulation data when simulation modal opens
  const { data: simData, isLoading: simLoading } = useQuery({
    queryKey: ["rec-simulation", simulationModalRecId],
    queryFn: () => apiFetch<any>(`/api/recommendations/${simulationModalRecId}/simulation`),
    enabled: Boolean(simulationModalRecId),
  });

  // Query verification data when resolve modal opens
  const { data: verifyData, isLoading: verifyLoading, refetch: refetchVerify } = useQuery({
    queryKey: ["rec-verify", resolveModalRecId],
    queryFn: () => apiFetch<any>(`/api/recommendations/${resolveModalRecId}/verify`),
    enabled: Boolean(resolveModalRecId),
  });

  // When shortageData loads, set default supplier and quantity
  React.useEffect(() => {
    if (shortageData) {
      const primary = shortageData.suppliers?.find((s: any) => s.is_primary) || shortageData.suppliers?.[0];
      if (primary) setSelectedSupplierId(primary.supplier_id);
      setProposedQty(shortageData.calculation?.recommended_purchase_qty || 0);
      setProposalReason(`Replenishment to cover order shortage for ${shortageData.material_code}`);
    }
  }, [shortageData]);

  // Mutations
  const createProposalMut = useMutation({
    mutationFn: (payload: { recId: number; supplierId: number; qty: number; reason: string }) =>
      apiFetch<any>(`/api/recommendations/${payload.recId}/create-proposal`, {
        method: "POST",
        body: JSON.stringify({
          supplier_id: payload.supplierId,
          proposed_qty: payload.qty,
          reason: payload.reason,
        }),
      }),
    onSuccess: (res) => {
      setProposalModalRecId(null);
      setCreatedProposalResult(res);
      setFeedback(`Purchase Proposal ${res.proposal_code} created successfully (Pending Approval).`);
      void qc.invalidateQueries();
    },
    onError: (err: any) => setFeedback(`Failed to create proposal: ${err.message}`),
  });

  const resolveMut = useMutation({
    mutationFn: (payload: { recId: number; force?: boolean; reason?: string; evidence?: string }) =>
      apiFetch<any>(`/api/recommendations/${payload.recId}/resolve`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: (res) => {
      setResolveModalRecId(null);
      setOverrideActive(false);
      setOverrideReason("");
      setOverrideEvidence("");
      setFeedback(res.message || "Recommendation successfully marked as resolved.");
      void qc.invalidateQueries();
    },
    onError: (err: any) => setFeedback(`Resolution failed: ${err.message}`),
  });

  const approveProposalMut = useMutation({
    mutationFn: (propId: number) =>
      apiFetch<any>(`/api/proposals/${propId}/decision`, {
        method: "POST",
        body: JSON.stringify({
          decision: "Approved",
          comment: "Approved from Solve Delivery Problems",
          confirmed: true,
        }),
      }),
    onSuccess: (res) => {
      setFeedback(`Proposal ${res.proposal_code} approved! Confirmed PO ${res.created_po_id ? "created" : ""} and supply added to Net Availability.`);
      void qc.invalidateQueries();
    },
    onError: (err: any) => setFeedback(`Approval failed: ${err.message}`),
  });

  const dismissMut = useMutation({
    mutationFn: (recId: number) =>
      apiFetch<any>(`/api/recommendations/${recId}/action?action=dismiss`, { method: "POST" }),
    onSuccess: () => {
      setDismissModal(null);
      setFeedback("Recommendation dismissed and archived.");
      void qc.invalidateQueries();
    },
    onError: (err: any) => setFeedback(`Dismiss failed: ${err.message}`),
  });

  React.useEffect(() => {
    if (proposalModalRecId || simulationModalRecId || resolveModalRecId || selectedEvidence) {
      const originalOverflow = document.body.style.overflow;
      document.body.style.overflow = "hidden";
      return () => {
        document.body.style.overflow = originalOverflow;
      };
    }
  }, [proposalModalRecId, simulationModalRecId, resolveModalRecId, selectedEvidence]);

  const filteredRecs = useMemo(() => {
    return (recs || []).filter((r: any) => {
      const st = (r.status || "").toUpperCase();
      if (statusView === "ACTIVE" && ["PROPOSAL_CREATED", "RESOLVED", "DISMISSED"].includes(st)) return false;
      if (statusView === "IN_PROGRESS" && st !== "PROPOSAL_CREATED") return false;
      if (statusView === "CLOSED" && !["RESOLVED", "DISMISSED"].includes(st)) return false;
      if (!searchTerm) return true;
      const lc = searchTerm.toLowerCase();
      return (
        r.title.toLowerCase().includes(lc) ||
        r.problem_description.toLowerCase().includes(lc) ||
        (r.related_records || []).join(" ").toLowerCase().includes(lc)
      );
    });
  }, [recs, searchTerm, statusView]);

  const stats = useMemo(() => {
    const all = recs || [];
    return {
      total: all.length,
      high: all.filter((r: any) => (r.priority?.toUpperCase() === "HIGH" || r.priority?.toUpperCase() === "CRITICAL") && !["PROPOSAL_CREATED", "RESOLVED", "DISMISSED"].includes(r.status?.toUpperCase())).length,
      pending: all.filter((r: any) => !["PROPOSAL_CREATED", "RESOLVED", "DISMISSED"].includes(r.status?.toUpperCase())).length,
      resolved: all.filter((r: any) => r.status?.toUpperCase() === "RESOLVED").length,
    };
  }, [recs]);

  if (isLoading) return <LoadingState label="Loading factory recommendations..." />;

  const canCreateProp = ["INVENTORY_PLANNER", "PROCUREMENT_MANAGER", "ADMIN"].includes(user?.role_name || "");
  const canResolve = ["INVENTORY_PLANNER", "OPERATIONS_MANAGER", "ADMIN"].includes(user?.role_name || "");
  const canApprove = ["PROCUREMENT_MANAGER", "ADMIN"].includes(user?.role_name || "");

  const categories = [
    "ALL",
    "Reorder Material",
    "Expedite Supplier Delivery",
    "Reallocate Inventory",
    "Review Customer Order",
    "Investigate Data Feed",
    "Increase Safety Stock",
  ];

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-24">
      {/* Header */}
      <PageHeader
        title="Solve Delivery Problems"
        description="Step-by-step solutions to fix material shortages, prevent order delays, and balance factory stock. Simulate outcomes before taking action."
        actions={
          <div className="flex items-center gap-2">
            <div className="relative">
              <Search className="h-3.5 w-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                placeholder="Search solutions, materials, orders..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="pl-8 pr-3 py-1.5 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 w-64 focus:outline-none focus:ring-1 focus:ring-blue-500 shadow-sm"
              />
            </div>
          </div>
        }
      />

      {/* KPI Overview Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
            <span>Total Identified</span>
            <Lightbulb className="h-4 w-4 text-slate-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900 dark:text-slate-100">{stats.total}</div>
          <div className="text-[11px] text-slate-400 mt-0.5">Identified by StockPilot engine</div>
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm">
          <div className="flex items-center justify-between text-rose-600 text-xs font-medium">
            <span>Urgent Attention</span>
            <AlertTriangle className="h-4 w-4 text-rose-500" />
          </div>
          <div className="mt-2 text-2xl font-bold text-rose-600">{stats.high}</div>
          <div className="text-[11px] text-slate-400 mt-0.5">Customer delivery at risk</div>
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm">
          <div className="flex items-center justify-between text-amber-600 text-xs font-medium">
            <span>Action Pending</span>
            <Clock className="h-4 w-4 text-amber-500" />
          </div>
          <div className="mt-2 text-2xl font-bold text-amber-600">{stats.pending}</div>
          <div className="text-[11px] text-slate-400 mt-0.5">Awaiting PO creation or decision</div>
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm">
          <div className="flex items-center justify-between text-emerald-600 text-xs font-medium">
            <span>Verified & Resolved</span>
            <CheckCircle2 className="h-4 w-4 text-emerald-500" />
          </div>
          <div className="mt-2 text-2xl font-bold text-emerald-600">{stats.resolved}</div>
          <div className="text-[11px] text-slate-400 mt-0.5">Verified in factory audit</div>
        </div>
      </div>

      {/* Status View Tabs */}
      <div className="flex flex-wrap items-center gap-2">
        {[
          { key: "ACTIVE", label: "Active Problems" },
          { key: "IN_PROGRESS", label: "PO / Proposal Created" },
          { key: "CLOSED", label: "Resolved & Dismissed" },
          { key: "ALL", label: "All" },
        ].map((v) => (
          <button
            key={v.key}
            onClick={() => setStatusView(v.key as any)}
            className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition-colors ${
              statusView === v.key
                ? "bg-[#172554] text-white"
                : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"
            }`}
          >
            {v.label}
          </button>
        ))}
      </div>

      {/* Feedback Banner */}
      {feedback && (
        <div className="rounded-xl border border-blue-200 dark:border-blue-800 bg-blue-50 dark:bg-blue-950/40 px-4 py-3 text-xs font-medium text-blue-900 dark:text-blue-200 flex items-center justify-between shadow-sm">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-blue-600 shrink-0" />
            <span>{feedback}</span>
          </div>
          <button onClick={() => setFeedback("")} className="text-slate-400 hover:text-slate-600">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Category Filter Pills */}
      <div className="flex flex-wrap gap-2">
        {categories.map((c) => {
          const meta = CATEGORY_META[c];
          const isActive = category === c;
          return (
            <button
              key={c}
              onClick={() => setCategory(c)}
              className={`rounded-xl border px-3.5 py-2 text-xs font-medium flex items-center gap-2 transition-all ${
                isActive
                  ? "bg-[#172554] text-white border-[#172554] shadow-sm"
                  : "bg-white dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:border-slate-300"
              }`}
            >
              {meta && <meta.icon className={`h-3.5 w-3.5 ${isActive ? "text-white" : meta.color}`} />}
              {c === "ALL" ? "All Recommendations" : c}
            </button>
          );
        })}
      </div>

      {/* Main Recommendation Cards */}
      <div className="space-y-4">
        {filteredRecs.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 bg-slate-50/50 dark:bg-slate-900/40 p-12 text-center">
            <CheckCircle2 className="h-8 w-8 text-emerald-500 mx-auto mb-3" />
            <h4 className="text-sm font-semibold text-slate-700 dark:text-slate-300">All delivery problems resolved</h4>
            <p className="text-xs text-slate-500 mt-1">No active issues found for the selected category.</p>
          </div>
        ) : (
          filteredRecs.map((r: any) => {
            const meta = CATEGORY_META[r.category] || { icon: Lightbulb, color: "text-slate-500", bgColor: "bg-slate-50" };
            const isExpanded = expandedId === r.id;
            const isHighPriority = r.priority?.toUpperCase() === "HIGH" || r.priority?.toUpperCase() === "CRITICAL";
            const isResolved = r.status?.toUpperCase() === "RESOLVED";
            const isProposalCreated = r.status?.toUpperCase() === "PROPOSAL_CREATED";

            return (
              <div
                key={r.id}
                className={`rounded-2xl border bg-white dark:bg-slate-900 shadow-sm transition-all ${
                  isResolved
                    ? "border-emerald-200 bg-emerald-50/20 dark:border-emerald-900/40"
                    : isHighPriority
                    ? "border-amber-200 dark:border-amber-900/60 shadow-amber-50/50"
                    : "border-slate-200 dark:border-slate-800"
                }`}
              >
                <div className="p-5">
                  {/* Top Metadata Row */}
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 dark:border-slate-800 pb-3 mb-3">
                    <div className="flex items-center gap-2">
                      <span className="flex items-center gap-1.5 font-bold text-xs">
                        {isHighPriority && (
                          <span className="relative flex h-2 w-2">
                            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-red-400 opacity-75" />
                            <span className="relative inline-flex rounded-full h-2 w-2 bg-red-500" />
                          </span>
                        )}
                        <StatusBadge status={r.priority} />
                      </span>
                      <span className="text-xs font-mono font-semibold text-slate-500">
                        {r.recommendation_code}
                      </span>
                      <span className="text-slate-300 dark:text-slate-700">|</span>
                      <span className="text-xs text-slate-600 dark:text-slate-400 flex items-center gap-1">
                        <meta.icon className={`h-3.5 w-3.5 ${meta.color}`} />
                        {r.category}
                      </span>
                    </div>

                    <div className="flex items-center gap-2">
                      <span
                        className={`text-xs px-2.5 py-0.5 rounded-full font-semibold ${
                          isResolved
                            ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/60 dark:text-emerald-300"
                            : isProposalCreated
                            ? "bg-blue-100 text-blue-800 dark:bg-blue-900/60 dark:text-blue-300"
                            : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                        }`}
                      >
                        {isResolved ? "Verified Resolved" : isProposalCreated ? "PO Proposal Created" : r.status}
                      </span>
                    </div>
                  </div>

                  {/* Body Content */}
                  <div>
                    <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
                      {r.title}
                    </h3>
                    <p className="text-xs text-slate-600 dark:text-slate-300 mt-1 leading-relaxed">
                      {r.problem_description}
                    </p>

                    <div className="mt-3 rounded-xl bg-slate-50 dark:bg-slate-800/60 p-3 text-xs space-y-1.5 border border-slate-100 dark:border-slate-800">
                      <div>
                        <strong className="text-slate-700 dark:text-slate-200">Recommended Solution: </strong>
                        <span className="text-slate-600 dark:text-slate-300">{r.suggested_action}</span>
                      </div>
                      <div>
                        <strong className="text-slate-700 dark:text-slate-200">Expected Result: </strong>
                        <span className="text-slate-600 dark:text-slate-300">{r.expected_impact}</span>
                      </div>
                    </div>

                    {/* Related Records Badges */}
                    {r.related_records && r.related_records.length > 0 && (
                      <div className="mt-3 flex flex-wrap items-center gap-1.5">
                        <span className="text-[11px] text-slate-400 font-medium">Related Records:</span>
                        {r.related_records.map((rec: string, i: number) => {
                          const isOrder = rec.startsWith("ORD-");
                          const isMat = rec.startsWith("RM-");
                          return (
                            <Link
                              key={i}
                              to={isOrder ? `/orders/${rec}` : isMat ? `/inventory/${rec}` : "#"}
                              className="text-[11px] font-mono font-medium px-2 py-0.5 rounded bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-blue-600 hover:text-blue-700 hover:border-blue-300 transition-colors flex items-center gap-1"
                            >
                              {rec}
                              <ExternalLink className="h-2.5 w-2.5" />
                            </Link>
                          );
                        })}
                      </div>
                    )}
                  </div>
                </div>

                {/* Bottom Action Toolbar */}
                <div className="bg-slate-50/80 dark:bg-slate-800/40 px-5 py-3 rounded-b-2xl border-t border-slate-100 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    {/* 1. SIMULATE BUTTON */}
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setSimulationModalRecId(r.id)}
                      className="bg-white dark:bg-slate-800 shadow-xs text-xs font-semibold"
                    >
                      <Play className="h-3.5 w-3.5 text-blue-600" />
                      Simulate Impact
                    </Button>

                    {/* 2. CREATE PO PROPOSAL BUTTON */}
                    {canCreateProp && !isResolved && (
                      <Button
                        variant="primary"
                        size="sm"
                        onClick={() => setProposalModalRecId(r.id)}
                        className="bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold shadow-xs"
                      >
                        <FilePlus2 className="h-3.5 w-3.5" />
                        Create PO Proposal
                      </Button>
                    )}

                    {/* Proposal Link and 1-Click Approve */}
                    {isProposalCreated && (
                      <div className="flex items-center gap-2">
                        {r.action_payload?.generated_proposal_code && (
                          <Link
                            to="/purchase-orders"
                            className="text-xs font-semibold text-blue-600 dark:text-blue-400 hover:underline flex items-center gap-1"
                          >
                            <FileCheck2 className="h-3.5 w-3.5" />
                            View Proposal {r.action_payload.generated_proposal_code}
                          </Link>
                        )}
                        {canApprove && r.action_payload?.proposal_id && (
                          <Button
                            variant="primary"
                            size="sm"
                            loading={approveProposalMut.isPending}
                            onClick={() => approveProposalMut.mutate(r.action_payload.proposal_id)}
                            className="bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
                          >
                            <Check className="h-3 w-3 mr-1" />
                            Approve PO Now
                          </Button>
                        )}
                      </div>
                    )}
                  </div>

                  <div className="flex items-center gap-2">
                    {/* 3. MARK RESOLVED (TICK BUTTON) */}
                    {canResolve && !isResolved && (
                      <button
                        onClick={() => setResolveModalRecId(r.id)}
                        title="Verify problem and mark resolved"
                        className="h-8 w-8 rounded-lg bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200 dark:border-emerald-800 text-emerald-600 dark:text-emerald-400 flex items-center justify-center hover:bg-emerald-100 transition-colors shadow-xs"
                      >
                        <Check className="h-4 w-4" />
                      </button>
                    )}

                    {/* 4. DISMISS BUTTON */}
                    {!isResolved && (
                      <button
                        onClick={() => setDismissModal(r)}
                        title="Dismiss non-critical alert"
                        className="h-8 w-8 rounded-lg bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 flex items-center justify-center transition-colors shadow-xs"
                      >
                        <X className="h-4 w-4" />
                      </button>
                    )}

                    {/* Supporting Evidence Drawer */}
                    {r.supporting_evidence && (
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => setSelectedEvidence(r)}
                        className="text-xs text-slate-500"
                      >
                        <Eye className="h-3 w-3 mr-1" />
                        Data Evidence
                      </Button>
                    )}
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* ========================================================= */}
      {/* 1. INTERACTIVE CREATE PO PROPOSAL MODAL                   */}
      {/* ========================================================= */}
      {proposalModalRecId && createPortal(
        <div className="fixed inset-0 z-[9999] flex items-center justify-center bg-slate-900/60 p-4 sm:p-6 backdrop-blur-xs overflow-y-auto">
          <div className="w-full max-w-2xl rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-2xl max-h-[88vh] flex flex-col my-auto animate-scale-in">
            <div className="flex items-start justify-between gap-3 p-6 pb-4 border-b border-slate-100 dark:border-slate-800 shrink-0">
              <div className="flex items-center gap-3">
                <div className="h-10 w-10 rounded-xl bg-blue-50 dark:bg-blue-950 text-blue-600 flex items-center justify-center">
                  <FilePlus2 className="h-5 w-5" />
                </div>
                <div>
                  <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">
                    Create Purchase Order Proposal
                  </h3>
                  <p className="text-xs text-slate-500">
                    Calculated from live unfulfilled demand and material net availability.
                  </p>
                </div>
              </div>
              <button onClick={() => setProposalModalRecId(null)} className="text-slate-400 hover:text-slate-600">
                <X className="h-5 w-5" />
              </button>
            </div>

            {shortageLoading ? (
              <div className="py-12">
                <LoadingState label="Calculating true material shortage and supplier pricing..." />
              </div>
            ) : shortageData ? (
              <>
                <div className="space-y-4 p-6 overflow-y-auto flex-1 text-xs">
                  {/* Anti-Duplicate Alert if applicable */}
                  {shortageData.duplicate_prevention?.has_duplicate_proposal && (
                    <div className="rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-amber-800 flex items-start gap-2.5">
                      <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
                      <div>
                        <strong className="block font-semibold">Active Proposal Already Exists:</strong>
                        <span>{shortageData.duplicate_prevention.message}</span>
                      </div>
                    </div>
                  )}

                {/* Inventory & Demand Breakdown */}
                <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-4 border border-slate-200 dark:border-slate-700 grid grid-cols-2 sm:grid-cols-4 gap-3 text-center">
                  <div>
                    <span className="text-slate-400 block text-[10px] uppercase font-semibold">On-Hand</span>
                    <strong className="text-sm text-slate-900 dark:text-slate-100">{shortageData.inventory?.on_hand} {shortageData.unit}</strong>
                  </div>
                  <div>
                    <span className="text-slate-400 block text-[10px] uppercase font-semibold">Allocated</span>
                    <strong className="text-sm text-slate-700 dark:text-slate-300">{shortageData.inventory?.allocated} {shortageData.unit}</strong>
                  </div>
                  <div>
                    <span className="text-slate-400 block text-[10px] uppercase font-semibold">In Transit</span>
                    <strong className="text-sm text-blue-600">{shortageData.inventory?.confirmed_incoming} {shortageData.unit}</strong>
                  </div>
                  <div>
                    <span className="text-slate-400 block text-[10px] uppercase font-semibold">Net Shortage</span>
                    <strong className="text-sm text-rose-600">{shortageData.calculation?.net_shortage} {shortageData.unit}</strong>
                  </div>
                </div>

                {/* Supplier Selection Comparison Table */}
                <div>
                  <label className="block font-semibold text-slate-800 dark:text-slate-200 mb-2">
                    Select Supplier ({shortageData.suppliers?.length || 0} available)
                  </label>
                  <div className="border border-slate-200 dark:border-slate-700 rounded-xl overflow-hidden max-h-48 overflow-y-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-slate-50 dark:bg-slate-800 text-slate-500 border-b border-slate-200 dark:border-slate-700">
                        <tr>
                          <th className="py-2 px-3">Select</th>
                          <th className="py-2 px-3">Supplier</th>
                          <th className="py-2 px-3">Lead Time</th>
                          <th className="py-2 px-3">Unit Cost</th>
                          <th className="py-2 px-3">Expected ETA</th>
                          <th className="py-2 px-3">On-Time %</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                        {(shortageData.suppliers || []).map((s: any) => (
                          <tr
                            key={s.supplier_id}
                            onClick={() => setSelectedSupplierId(s.supplier_id)}
                            className={`cursor-pointer transition-colors ${
                              selectedSupplierId === s.supplier_id
                                ? "bg-blue-50/80 dark:bg-blue-950/40"
                                : "hover:bg-slate-50 dark:hover:bg-slate-800/40"
                            }`}
                          >
                            <td className="py-2 px-3">
                              <input
                                type="radio"
                                name="supplier"
                                checked={selectedSupplierId === s.supplier_id}
                                onChange={() => setSelectedSupplierId(s.supplier_id)}
                                className="text-blue-600"
                              />
                            </td>
                            <td className="py-2 px-3 font-semibold text-slate-800 dark:text-slate-100">
                              {s.supplier_name}
                              {s.is_primary && (
                                <span className="ml-1.5 text-[10px] px-1.5 py-0.2 rounded bg-blue-100 text-blue-700 font-normal">
                                  Primary
                                </span>
                              )}
                            </td>
                            <td className="py-2 px-3 text-slate-600 dark:text-slate-300">{s.lead_time_days} days</td>
                            <td className="py-2 px-3 font-mono">${s.unit_cost.toFixed(2)}</td>
                            <td className="py-2 px-3 text-slate-600 dark:text-slate-300">{s.expected_delivery_date}</td>
                            <td className="py-2 px-3">
                              <span className={`font-semibold ${s.on_time_delivery_rate >= 80 ? "text-emerald-600" : "text-amber-600"}`}>
                                {s.on_time_delivery_rate !== null ? `${s.on_time_delivery_rate}%` : "90%"}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Quantity and Reason Inputs */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                  <div>
                    <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">
                      Purchase Quantity ({shortageData.unit})
                    </label>
                    <input
                      type="number"
                      min="1"
                      value={proposedQty}
                      onChange={(e) => setProposedQty(Number(e.target.value))}
                      className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm font-semibold text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-1 focus:ring-blue-500"
                    />
                    <span className="text-[10px] text-slate-400 mt-0.5 block">
                      Recommended: {shortageData.calculation?.recommended_purchase_qty} {shortageData.unit}
                    </span>
                  </div>

                  <div>
                    <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">
                      Total Estimated Cost
                    </label>
                    <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2 text-sm font-bold text-slate-900 dark:text-slate-100">
                      ${((proposedQty || 0) * (shortageData.unit_cost || 0)).toLocaleString("en-US", { minimumFractionDigits: 2 })}
                    </div>
                    <span className="text-[10px] text-slate-400 mt-0.5 block">
                      Unit price: ${shortageData.unit_cost?.toFixed(2)} / {shortageData.unit}
                    </span>
                  </div>
                </div>

                <div>
                  <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">
                    Procurement Justification Reason
                  </label>
                  <textarea
                    rows={2}
                    value={proposalReason}
                    onChange={(e) => setProposalReason(e.target.value)}
                    className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 p-2.5 text-xs text-slate-800 dark:text-slate-200 focus:outline-none focus:ring-1 focus:ring-blue-500"
                  />
                </div>

                </div>

                {/* Modal Footer */}
                <div className="flex items-center justify-between px-6 py-3 border-t border-slate-100 dark:border-slate-800 bg-slate-50/60 dark:bg-slate-800/40 rounded-b-2xl shrink-0">
                  <span className="text-[11px] text-slate-400">
                    * Created in <strong>Pending Approval</strong> status for Procurement review.
                  </span>
                  <div className="flex items-center gap-2">
                    <Button variant="outline" size="sm" onClick={() => setProposalModalRecId(null)}>
                      Cancel
                    </Button>
                    <Button
                      variant="primary"
                      size="sm"
                      loading={createProposalMut.isPending}
                      disabled={!selectedSupplierId || proposedQty <= 0}
                      onClick={() =>
                        createProposalMut.mutate({
                          recId: proposalModalRecId,
                          supplierId: selectedSupplierId!,
                          qty: proposedQty,
                          reason: proposalReason,
                        })
                      }
                      className="bg-blue-600 hover:bg-blue-700 text-white"
                    >
                      Create Proposal
                    </Button>
                  </div>
                </div>
              </>
            ) : null}
          </div>
        </div>,
        document.body
      )}

      {/* Proposal Created Success Banner */}
      {createdProposalResult && (
        <ConfirmModal
          open={Boolean(createdProposalResult)}
          title="Purchase Proposal Submitted"
          description={`Proposal ${createdProposalResult.proposal_code} has been submitted to the procurement approval queue.`}
          confirmLabel="View in Purchase Orders"
          onConfirm={() => {
            setCreatedProposalResult(null);
            window.location.href = "/purchase-orders";
          }}
          onClose={() => setCreatedProposalResult(null)}
        >
          <div className="rounded-xl bg-slate-50 dark:bg-slate-800 p-3.5 text-xs space-y-1.5 border border-slate-200 dark:border-slate-700">
            <div><strong>Material:</strong> {createdProposalResult.material_code} ({createdProposalResult.material_name})</div>
            <div><strong>Quantity:</strong> {createdProposalResult.proposed_qty} {createdProposalResult.unit}</div>
            <div><strong>Supplier:</strong> {createdProposalResult.supplier_name}</div>
            <div><strong>Total Estimated Cost:</strong> ${createdProposalResult.estimated_total_cost?.toLocaleString()}</div>
            <div><strong>Status:</strong> <span className="text-amber-600 font-semibold">{createdProposalResult.status}</span></div>
          </div>
        </ConfirmModal>
      )}

      {/* ========================================================= */}
      {/* 2. RICH MULTI-SCENARIO SIMULATION REPORT MODAL            */}
      {/* ========================================================= */}
      {simulationModalRecId && createPortal(
        <div className="fixed inset-0 z-[9999] flex items-center justify-center bg-slate-900/60 p-4 sm:p-6 backdrop-blur-xs overflow-y-auto">
          <div className="w-full max-w-3xl rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-2xl max-h-[88vh] flex flex-col my-auto animate-scale-in">
            <div className="flex items-start justify-between gap-3 p-6 pb-4 border-b border-slate-100 dark:border-slate-800 shrink-0">
              <div className="flex items-center gap-3">
                <div className="h-10 w-10 rounded-xl bg-blue-50 dark:bg-blue-950 text-blue-600 flex items-center justify-center">
                  <Play className="h-5 w-5" />
                </div>
                <div>
                  <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">
                    Decision Simulation Report
                  </h3>
                  <p className="text-xs text-slate-500">
                    Non-mutating impact evaluation across multiple operational scenarios.
                  </p>
                </div>
              </div>
              <button onClick={() => setSimulationModalRecId(null)} className="text-slate-400 hover:text-slate-600">
                <X className="h-5 w-5" />
              </button>
            </div>

            {simLoading ? (
              <div className="py-12">
                <LoadingState label="Simulating multi-scenario delivery impacts..." />
              </div>
            ) : simData ? (
              <>
                <div className="space-y-5 p-6 overflow-y-auto flex-1 text-xs">
                {/* A. Current Situation Card */}
                <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/60 p-4">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-2">
                    A. Current Situation
                  </span>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-slate-700 dark:text-slate-300">
                    <div>
                      <span className="text-slate-400 block text-[10px]">Target Material</span>
                      <strong>{simData.current_situation?.material_code}</strong>
                    </div>
                    <div>
                      <span className="text-slate-400 block text-[10px]">Shortage Quantity</span>
                      <strong className="text-rose-600">{simData.current_situation?.material_shortage} {simData.current_situation?.unit}</strong>
                    </div>
                    <div>
                      <span className="text-slate-400 block text-[10px]">Customer Deadline</span>
                      <strong>{simData.current_situation?.original_crd}</strong>
                    </div>
                    <div>
                      <span className="text-slate-400 block text-[10px]">Current Risk</span>
                      <strong className="text-amber-600">{simData.current_situation?.current_delivery_risk}</strong>
                    </div>
                  </div>
                </div>

                {/* B. Before-and-After Comparison Table */}
                <div>
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-2">
                    B. Before-and-After Comparison (Recommended Primary Action)
                  </span>
                  <div className="border border-slate-200 dark:border-slate-700 rounded-xl overflow-hidden">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-slate-50 dark:bg-slate-800 text-slate-500 border-b border-slate-200 dark:border-slate-700">
                        <tr>
                          <th className="py-2.5 px-3">Metric</th>
                          <th className="py-2.5 px-3">Current</th>
                          <th className="py-2.5 px-3">Simulated Outcome</th>
                          <th className="py-2.5 px-3">Operational Impact</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                        {(simData.comparison_table || []).map((row: any, i: number) => (
                          <tr key={i}>
                            <td className="py-2.5 px-3 font-semibold text-slate-800 dark:text-slate-200">{row.metric}</td>
                            <td className="py-2.5 px-3 text-slate-600 dark:text-slate-400">{row.current}</td>
                            <td className="py-2.5 px-3 font-semibold text-blue-600 dark:text-blue-400">{row.simulated}</td>
                            <td className="py-2.5 px-3 font-medium text-emerald-600 dark:text-emerald-400">{row.impact}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* C. Multiple Scenarios Comparison */}
                <div>
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-2">
                    C. Scenario Options Comparison
                  </span>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    {(simData.scenarios || []).map((sc: any, idx: number) => (
                      <div
                        key={idx}
                        className={`p-3.5 rounded-xl border ${
                          sc.is_feasible
                            ? "border-emerald-200 bg-emerald-50/30 dark:border-emerald-900/40"
                            : "border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-xs text-slate-900 dark:text-slate-100">{sc.scenario_name}</span>
                          <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${sc.is_feasible ? "bg-emerald-100 text-emerald-800" : "bg-rose-100 text-rose-800"}`}>
                            {sc.is_feasible ? "Feasible" : "Not Feasible"}
                          </span>
                        </div>
                        <p className="text-[11px] text-slate-600 dark:text-slate-300 mt-1">{sc.description}</p>
                        <div className="mt-2 pt-2 border-t border-slate-100 dark:border-slate-700/60 flex items-center justify-between text-[11px]">
                          <span className="text-slate-500">Projected Ship: <strong>{sc.projected_ship_date}</strong></span>
                          <span className="text-slate-500">Cost: <strong>${sc.estimated_additional_cost?.toFixed(2)}</strong></span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                </div>

                {/* Modal Footer */}
                <div className="flex items-center justify-between px-6 py-3 border-t border-slate-100 dark:border-slate-800 bg-slate-50/60 dark:bg-slate-800/40 rounded-b-2xl shrink-0">
                  <span className="text-[11px] text-slate-400 flex items-center gap-1">
                    <ShieldCheck className="h-3.5 w-3.5 text-emerald-500" />
                    Zero Real Data Modified (Safe Preview)
                  </span>
                  <div className="flex items-center gap-2">
                    <Button variant="outline" size="sm" onClick={() => setSimulationModalRecId(null)}>
                      Close Preview
                    </Button>
                    {canCreateProp && (
                      <Button
                        variant="primary"
                        size="sm"
                        onClick={() => {
                          const targetId = simulationModalRecId;
                          setSimulationModalRecId(null);
                          setProposalModalRecId(targetId);
                        }}
                        className="bg-blue-600 hover:bg-blue-700 text-white"
                      >
                        <FilePlus2 className="h-3.5 w-3.5 mr-1" />
                        Proceed to Create PO
                      </Button>
                    )}
                  </div>
                </div>
              </>
            ) : null}
          </div>
        </div>,
        document.body
      )}

      {/* ========================================================= */}
      {/* 3. PROBLEM-VERIFIED RESOLVE MODAL                         */}
      {/* ========================================================= */}
      {resolveModalRecId && createPortal(
        <div className="fixed inset-0 z-[9999] flex items-center justify-center bg-slate-900/60 p-4 sm:p-6 backdrop-blur-xs overflow-y-auto">
          <div className="w-full max-w-lg rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-2xl max-h-[88vh] flex flex-col my-auto animate-scale-in">
            <div className="flex items-start justify-between gap-3 p-6 pb-3 border-b border-slate-100 dark:border-slate-800 shrink-0">
              <div className="flex items-center gap-2.5">
                <div className="h-9 w-9 rounded-xl bg-emerald-50 text-emerald-600 flex items-center justify-center">
                  <Check className="h-5 w-5" />
                </div>
                <div>
                  <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">
                    Verify Problem Resolution
                  </h3>
                  <p className="text-xs text-slate-500">Checking current material stock and order allocations.</p>
                </div>
              </div>
              <button onClick={() => setResolveModalRecId(null)} className="text-slate-400 hover:text-slate-600">
                <X className="h-5 w-5" />
              </button>
            </div>

            {verifyLoading ? (
              <div className="py-8">
                <LoadingState label="Verifying material availability..." />
              </div>
            ) : verifyData ? (
              <>
                <div className="space-y-4 p-6 overflow-y-auto flex-1 text-xs">
                  {verifyData.can_resolve ? (
                    <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-emerald-800 space-y-2">
                      <div className="flex items-center gap-2 font-bold text-sm">
                        <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                        Problem Verified as Resolved!
                      </div>
                      <p className="text-xs leading-relaxed">{verifyData.message}</p>
                    </div>
                  ) : (
                    <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-rose-800 space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="flex items-center gap-1.5 font-bold text-sm">
                          <AlertCircle className="h-5 w-5 text-rose-600" />
                          Cannot Mark Resolved Yet
                        </span>
                        <span className="text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-rose-200 text-rose-900">
                          {verifyData.status_label}
                        </span>
                      </div>
                      <p className="text-xs leading-relaxed">{verifyData.message}</p>

                      <div className="pt-2 text-[11px] text-rose-700/80 border-t border-rose-200/60">
                        Merely generating a purchase proposal or waiting for shipments does not resolve the stock deficit. Once goods are received at the warehouse, the problem is marked resolved.
                      </div>
                    </div>
                  )}

                  {/* Collapsible Manual Override Option */}
                  {!verifyData.can_resolve && (
                    <div className="pt-2 border-t border-slate-100 dark:border-slate-800">
                      <button
                        type="button"
                        onClick={() => setOverrideActive(!overrideActive)}
                        className="text-xs text-slate-500 hover:text-slate-700 flex items-center justify-between w-full font-medium"
                      >
                        <span>Authorized Manual Override (Audit Logged)</span>
                        {overrideActive ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                      </button>

                      {overrideActive && (
                        <div className="mt-3 space-y-2.5 p-3 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700">
                          <div>
                            <label className="block text-[11px] font-semibold text-slate-700 dark:text-slate-300 mb-1">
                              Override Justification Reason (Required):
                            </label>
                            <textarea
                              rows={2}
                              value={overrideReason}
                              onChange={(e) => setOverrideReason(e.target.value)}
                              placeholder="e.g. Material acquired from local partner plant; order satisfied off-system."
                              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 p-2 text-xs"
                            />
                          </div>
                          <div>
                            <label className="block text-[11px] font-semibold text-slate-700 dark:text-slate-300 mb-1">
                              Audit Evidence / PO Reference:
                            </label>
                            <input
                              type="text"
                              value={overrideEvidence}
                              onChange={(e) => setOverrideEvidence(e.target.value)}
                              placeholder="e.g. Transfer Ticket #TT-9024"
                              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1.5 text-xs"
                            />
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>

                {/* Modal Footer */}
                <div className="flex flex-wrap items-center justify-end gap-2 px-6 py-3 border-t border-slate-100 dark:border-slate-800 bg-slate-50/60 dark:bg-slate-800/40 rounded-b-2xl shrink-0">
                  <Button variant="outline" size="sm" onClick={() => setResolveModalRecId(null)}>
                    Cancel
                  </Button>
                  {!verifyData.can_resolve && verifyData.condition === "SHORTAGE_EXISTS" && canCreateProp && (
                    <Button
                      variant="primary"
                      size="sm"
                      onClick={() => {
                        const targetId = resolveModalRecId;
                        setResolveModalRecId(null);
                        setProposalModalRecId(targetId);
                      }}
                      className="bg-blue-600 hover:bg-blue-700 text-white"
                    >
                      <FilePlus2 className="h-3.5 w-3.5 mr-1" />
                      Create Purchase Proposal
                    </Button>
                  )}
                  {!verifyData.can_resolve && (verifyData.condition === "AWAITING_APPROVAL" || verifyData.condition === "WAITING_FOR_MATERIAL") && (
                    <Link
                      to="/purchase-orders"
                      onClick={() => setResolveModalRecId(null)}
                      className="inline-flex items-center gap-1 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
                    >
                      Go to Purchase Orders <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  )}
                  {!verifyData.can_resolve && verifyData.condition === "AWAITING_APPROVAL" && canApprove && verifyData.details?.proposal_id && (
                    <Button
                      variant="primary"
                      size="sm"
                      loading={approveProposalMut.isPending}
                      onClick={async () => {
                        await approveProposalMut.mutateAsync(verifyData.details.proposal_id);
                        await refetchVerify();
                      }}
                      className="bg-emerald-600 hover:bg-emerald-700 text-white"
                    >
                      <Check className="h-3.5 w-3.5 mr-1" />
                      Approve Proposal & Commit PO
                    </Button>
                  )}
                  {!verifyData.can_resolve && !overrideActive && (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setOverrideActive(true)}
                      className="border-slate-300 text-slate-700 dark:text-slate-300 hover:bg-slate-100"
                    >
                      Planner Override
                    </Button>
                  )}
                  {verifyData.can_resolve ? (
                    <Button
                      variant="primary"
                      size="sm"
                      loading={resolveMut.isPending}
                      onClick={() => resolveMut.mutate({ recId: resolveModalRecId })}
                      className="bg-emerald-600 hover:bg-emerald-700 text-white"
                    >
                      Confirm Resolution
                    </Button>
                  ) : (
                    overrideActive && (
                      <Button
                        variant="danger"
                        size="sm"
                        disabled={!overrideReason || overrideReason.length < 5}
                        loading={resolveMut.isPending}
                        onClick={() =>
                          resolveMut.mutate({
                            recId: resolveModalRecId,
                            force: true,
                            reason: overrideReason,
                            evidence: overrideEvidence,
                          })
                        }
                      >
                        Force Mark Resolved
                      </Button>
                    )
                  )}
                </div>
              </>
            ) : null}
          </div>
        </div>,
        document.body
      )}

      {/* 4. DISMISS MODAL */}
      {dismissModal && (
        <ConfirmModal
          open={Boolean(dismissModal)}
          title="Dismiss Recommendation"
          description={`Dismiss ${dismissModal.recommendation_code}? It will be removed from your active queue and archived in the audit log.`}
          confirmLabel="Dismiss"
          variant="danger"
          loading={dismissMut.isPending}
          onConfirm={() => dismissMut.mutate(dismissModal.id)}
          onClose={() => setDismissModal(null)}
        />
      )}

      {/* 5. EVIDENCE MODAL */}
      {selectedEvidence && createPortal(
        <div className="fixed inset-0 z-[9999] flex items-center justify-center bg-slate-900/60 p-4 sm:p-6 backdrop-blur-xs overflow-y-auto">
          <div className="w-full max-w-lg rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-2xl max-h-[85vh] flex flex-col my-auto animate-scale-in">
            <div className="flex items-center justify-between p-6 pb-4 border-b border-slate-100 dark:border-slate-800 shrink-0">
              <div>
                <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                  Supporting Operational Evidence
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">{selectedEvidence.recommendation_code}</p>
              </div>
              <button
                onClick={() => setSelectedEvidence(null)}
                className="h-8 w-8 rounded-lg bg-slate-100 dark:bg-slate-800 flex items-center justify-center text-slate-400 hover:text-slate-700 transition-colors"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="p-6 overflow-y-auto flex-1">
              <pre className="rounded-xl bg-slate-950 text-slate-100 p-4 text-xs overflow-x-auto font-mono">
                {JSON.stringify(selectedEvidence.supporting_evidence, null, 2)}
              </pre>
            </div>
            <div className="flex items-center justify-end px-6 py-3 border-t border-slate-100 dark:border-slate-800 bg-slate-50/60 dark:bg-slate-800/40 rounded-b-2xl shrink-0">
              <Button variant="outline" size="sm" onClick={() => setSelectedEvidence(null)}>Close</Button>
            </div>
          </div>
        </div>,
        document.body
      )}
    </div>
  );
}
