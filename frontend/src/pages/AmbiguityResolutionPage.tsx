import React, { useState, useMemo } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  CheckCircle2,
  Edit3,
  SearchCheck,
  ShieldAlert,
  HelpCircle,
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Sparkles,
  Filter,
  Eye,
  ArrowRight,
  MessageSquare,
  X,
  Search,
} from "lucide-react";
import { apiFetch } from "../lib/api";
import { Button, Card, PageHeader, StatusBadge, InfoTooltip } from "../components/ui/DesignSystem";
import type { AmbiguityAnalysis } from "../types";

const TEST_INPUTS = [
  { text: "What is the cost of this?", category: "Missing Reference", hint: "Unspecified item — which material?" },
  { text: "Prioritize important orders.", category: "Vague Reference", hint: "What does 'important' mean?" },
  { text: "Reorder those materials.", category: "Missing Reference", hint: "Which materials? What quantity?" },
  { text: "Order enough RM-102.", category: "Quantity Ambiguity", hint: "How much is 'enough'?" },
  { text: "Deliver it soon.", category: "Temporal Ambiguity", hint: "What is 'soon'? Which delivery?" },
  { text: "Handle the critical orders.", category: "Action Ambiguity", hint: "What does 'handle' mean?" },
  { text: "Update all orders.", category: "Scope Ambiguity", hint: "Update what field? All orders?" },
  { text: "Can we order more RM-102?", category: "Intent Detection", hint: "Question or action request?" },
  { text: "How much RM-102 is available right now?", category: "Clear Query", hint: "No ambiguity expected" },
];

function UncertaintyMeter({ score, band }: { score: number; band: string }) {
  const color =
    band === "LOW"
      ? "bg-emerald-500"
      : band === "MODERATE"
      ? "bg-amber-500"
      : "bg-red-500";
  const textColor =
    band === "LOW"
      ? "text-emerald-600"
      : band === "MODERATE"
      ? "text-amber-600"
      : "text-red-600";

  return (
    <div className="flex items-center gap-2.5">
      <div className="flex-1 h-2.5 bg-slate-100 dark:bg-slate-800 rounded-full overflow-hidden max-w-32">
        <div
          className={`h-full rounded-full transition-all duration-500 ${color}`}
          style={{ width: `${score}%` }}
        />
      </div>
      <span className={`text-sm font-bold tabular-nums ${textColor}`}>
        {score}
      </span>
      <span className="text-[10px] text-slate-400">/100</span>
    </div>
  );
}

export function AmbiguityResolutionPage() {
  const qc = useQueryClient();
  const [text, setText] = useState("");
  const [analysis, setAnalysis] = useState<AmbiguityAnalysis | null>(null);
  const [customParam, setCustomParam] = useState("");
  const [resolvedBanner, setResolvedBanner] = useState("");
  const [resolutionResult, setResolutionResult] = useState<any>(null);
  const [showExplainer, setShowExplainer] = useState(false);
  const [historyFilter, setHistoryFilter] = useState<"all" | "pending" | "resolved">("all");
  const [historySearch, setHistorySearch] = useState("");

  const { data: history } = useQuery({
    queryKey: ["ambiguity-history"],
    queryFn: () => apiFetch<any[]>("/api/ambiguity/history"),
  });

  const filteredHistory = useMemo(() => {
    return (history || []).filter((r: any) => {
      const matchesSearch =
        historySearch === "" ||
        r.original_input.toLowerCase().includes(historySearch.toLowerCase());

      if (!matchesSearch) return false;
      if (historyFilter === "pending") return r.resolution_status !== "RESOLVED" && r.resolution_status !== "CORRECTED";
      if (historyFilter === "resolved") return r.resolution_status === "RESOLVED" || r.resolution_status === "CORRECTED";
      return true;
    });
  }, [history, historyFilter, historySearch]);

  const historyStats = useMemo(() => {
    const all = history || [];
    return {
      total: all.length,
      pending: all.filter((r: any) => r.resolution_status !== "RESOLVED" && r.resolution_status !== "CORRECTED").length,
      resolved: all.filter((r: any) => r.resolution_status === "RESOLVED" || r.resolution_status === "CORRECTED").length,
      avgUncertainty: all.length > 0 ? Math.round(all.reduce((sum: number, r: any) => sum + (r.uncertainty_score || 0), 0) / all.length) : 0,
    };
  }, [history]);

  const analyzeMut = useMutation({
    mutationFn: (inputText: string) =>
      apiFetch<AmbiguityAnalysis>("/api/ambiguity/analyze", {
        method: "POST",
        body: JSON.stringify({ text: inputText, context: { allow_prior_clarification: false } }),
      }),
    onSuccess: (res) => {
      setAnalysis(res);
      setResolvedBanner("");
      setResolutionResult(null);
      void qc.invalidateQueries({ queryKey: ["ambiguity-history"] });
    },
  });

  const clarifyMut = useMutation({
    mutationFn: (payload: { ambiguity_record_id: number; selected_interpretation: string; is_correction?: boolean }) =>
      apiFetch<any>("/api/ambiguity/resolve", {
        method: "POST",
        body: JSON.stringify({
          ...payload,
          spawn_agent_task: true,
          parameters: customParam ? { parameter_note: customParam } : undefined,
        }),
      }),
    onSuccess: (res) => {
      setResolvedBanner(`Validated & Resolved: "${res.resolved_instruction}"`);
      setResolutionResult(res);
      setCustomParam("");
      void qc.invalidateQueries({ queryKey: ["ambiguity-history"] });
      void qc.invalidateQueries({ queryKey: ["agents-tasks"] });
    },
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="What-If Simulator & Ambiguity Checker"
        description="Test instructions before executing them. The system catches vague requests and simulates outcomes to prevent costly procurement mistakes."
      />

      {/* Stats overview */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm">
          <div className="text-xs font-medium text-slate-500">Total Analyses</div>
          <div className="mt-1.5 text-2xl font-bold text-slate-900 dark:text-slate-100">{historyStats.total}</div>
        </div>
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm">
          <div className="text-xs font-medium text-amber-600">Awaiting Clarification</div>
          <div className="mt-1.5 text-2xl font-bold text-amber-600">{historyStats.pending}</div>
        </div>
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm">
          <div className="text-xs font-medium text-emerald-600">Resolved</div>
          <div className="mt-1.5 text-2xl font-bold text-emerald-600">{historyStats.resolved}</div>
        </div>
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm">
          <div className="text-xs font-medium text-blue-600">Avg. Uncertainty</div>
          <div className="mt-1.5 text-2xl font-bold text-blue-600">{historyStats.avgUncertainty}/100</div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Left: Analyzer */}
        <div className="lg:col-span-2 space-y-5">
          {/* Input Card */}
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-sm overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-100 dark:border-slate-800">
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Test an Instruction
              </h3>
              <p className="text-xs text-slate-500 mt-0.5">
                Type or select a sample instruction to see the AI's ambiguity analysis
              </p>
            </div>

            <div className="p-5">
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (text.trim()) analyzeMut.mutate(text);
                }}
                className="flex gap-2 mb-4"
              >
                <div className="relative flex-1">
                  <MessageSquare className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
                  <input
                    type="text"
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                    placeholder="Type an instruction like 'Order enough RM-102' or 'Prioritize important orders'..."
                    className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 pl-10 pr-4 py-2.5 text-sm focus:border-blue-400 focus:bg-white dark:focus:bg-slate-900 focus:outline-none focus:ring-1 focus:ring-blue-200 transition-all"
                  />
                </div>
                <Button type="submit" loading={analyzeMut.isPending} className="rounded-xl">
                  <SearchCheck className="h-4 w-4" />
                  Analyze
                </Button>
              </form>

              {/* Sample chips — categorized */}
              <div className="space-y-2">
                <span className="text-[11px] font-medium text-slate-400 uppercase tracking-wider">Example instructions (click to analyze):</span>
                <div className="flex flex-wrap gap-2">
                  {TEST_INPUTS.map((sample) => (
                    <button
                      key={sample.text}
                      onClick={() => {
                        setText(sample.text);
                        analyzeMut.mutate(sample.text);
                      }}
                      className="group relative rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-1.5 text-xs hover:border-blue-400 hover:bg-blue-50/50 dark:hover:bg-blue-950/30 transition-all text-left"
                    >
                      <div className="font-medium text-slate-700 dark:text-slate-200">{sample.text}</div>
                      <div className="text-[10px] text-slate-400 mt-0.5">{sample.hint}</div>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>

          {/* Success banner */}
          {resolvedBanner && (
            <div className="rounded-xl border border-emerald-200 dark:border-emerald-800 bg-emerald-50 dark:bg-emerald-950/40 px-4 py-3 text-xs font-medium text-emerald-700 dark:text-emerald-300 flex items-center gap-2 shadow-sm">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              <span>{resolvedBanner}</span>
            </div>
          )}

          {/* Analysis Result */}
          {analysis && (
            <div className="rounded-xl border-2 border-blue-200 dark:border-blue-800 bg-white dark:bg-slate-900 shadow-md overflow-hidden">
              {/* Header */}
              <div className="px-5 py-4 border-b border-slate-100 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-800/30">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    {analysis.detected_ambiguity ? (
                      <div className="h-8 w-8 rounded-lg bg-amber-50 dark:bg-amber-950/40 flex items-center justify-center">
                        <AlertTriangle className="h-4.5 w-4.5 text-amber-600" />
                      </div>
                    ) : (
                      <div className="h-8 w-8 rounded-lg bg-emerald-50 dark:bg-emerald-950/40 flex items-center justify-center">
                        <CheckCircle2 className="h-4.5 w-4.5 text-emerald-600" />
                      </div>
                    )}
                    <div>
                      <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                        {analysis.detected_ambiguity ? "Ambiguity Detected — Clarification Needed" : "No Ambiguity — Ready to Proceed"}
                      </h4>
                      <div className="flex items-center gap-2 mt-0.5">
                        <StatusBadge status={analysis.ambiguity_category} />
                        <StatusBadge status={analysis.uncertainty_band} />
                        <span className="text-[10px] text-slate-400">{analysis.analysis_mode}</span>
                      </div>
                    </div>
                  </div>
                  <UncertaintyMeter score={analysis.uncertainty_score} band={analysis.uncertainty_band} />
                </div>
              </div>

              <div className="p-5 space-y-4">
                {/* What was analyzed */}
                <div className="rounded-lg bg-slate-50 dark:bg-slate-800/60 p-3.5">
                  <div className="text-[10px] uppercase tracking-wider font-semibold text-slate-400 mb-1">Input analyzed</div>
                  <div className="text-sm font-medium text-slate-800 dark:text-slate-200">"{analysis.original_input}"</div>
                  {analysis.unclear_phrase && (
                    <div className="mt-2 text-xs text-slate-600 dark:text-slate-300">
                      Problematic phrase: <code className="rounded bg-amber-100 dark:bg-amber-900/60 px-1.5 py-0.5 text-amber-700 dark:text-amber-300 font-semibold">{analysis.unclear_phrase}</code>
                    </div>
                  )}
                </div>

                {/* Decision behavior */}
                <div className="rounded-lg border border-slate-100 dark:border-slate-700 p-3.5 flex items-center gap-3">
                  <div className="h-8 w-8 rounded-lg bg-blue-50 dark:bg-blue-950/40 flex items-center justify-center shrink-0">
                    <Sparkles className="h-4 w-4 text-blue-600" />
                  </div>
                  <div>
                    <div className="text-[10px] uppercase tracking-wider font-semibold text-slate-400">AI Decision</div>
                    <div className="text-xs text-slate-700 dark:text-slate-200 font-medium">{analysis.decision_behavior}</div>
                  </div>
                </div>

                {/* Clarification options */}
                {analysis.detected_ambiguity ? (
                  <div className="space-y-3">
                    <div className="text-sm font-semibold text-slate-800 dark:text-slate-200">
                      {analysis.clarification_question || "Which of these did you mean?"}
                    </div>

                    <input
                      type="text"
                      value={customParam}
                      onChange={(e) => setCustomParam(e.target.value)}
                      placeholder="Optional: provide exact parameters (e.g. quantity=70, date=2026-12-05)..."
                      className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-4 py-2 text-xs focus:border-blue-400 focus:outline-none"
                    />

                    <div className="space-y-2">
                      {analysis.possible_interpretations.map((opt, idx) => (
                        <button
                          key={idx}
                          disabled={!analysis.id || clarifyMut.isPending}
                          onClick={() => analysis.id && clarifyMut.mutate({ ambiguity_record_id: analysis.id, selected_interpretation: opt })}
                          className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:border-blue-400 hover:bg-blue-50/50 dark:hover:bg-blue-950/30 px-4 py-3 text-left transition-all flex items-center gap-3 group"
                        >
                          <span className="h-6 w-6 rounded-full border-2 border-slate-300 group-hover:border-blue-500 flex items-center justify-center shrink-0 transition-colors">
                            <span className="h-2.5 w-2.5 rounded-full bg-transparent group-hover:bg-blue-500 transition-colors" />
                          </span>
                          <div>
                            <span className="text-sm font-medium text-slate-700 dark:text-slate-200">{opt}</span>
                          </div>
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  <div className="rounded-xl bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800 p-4 flex items-center gap-3">
                    <CheckCircle2 className="h-5 w-5 text-emerald-600 shrink-0" />
                    <div>
                      <div className="text-sm font-semibold text-emerald-800 dark:text-emerald-200">Clear instruction</div>
                      <div className="text-xs text-emerald-600 dark:text-emerald-400 mt-0.5">
                        This instruction is clear enough to proceed without asking unnecessary questions.
                      </div>
                    </div>
                  </div>
                )}

                {resolutionResult && (
                  <div className="mt-4 rounded-xl border border-blue-200 dark:border-blue-800 bg-blue-50/40 dark:bg-blue-950/20 p-4 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-blue-900 dark:text-blue-200">
                        Business Validation & Calculation Breakdown ({resolutionResult.validation_status})
                      </span>
                      {resolutionResult.agent_task && (
                        <Link
                          to="/agent-workspace"
                          className="inline-flex items-center gap-1 rounded-lg bg-[#172554] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#1E3A8A]"
                        >
                          Continue in Agent Workspace ({resolutionResult.agent_task.task_code}) <ArrowRight className="h-3.5 w-3.5" />
                        </Link>
                      )}
                    </div>
                    <div className="space-y-1 text-xs">
                      {(resolutionResult.validation_steps || []).map((st: any, idx: number) => (
                        <div key={idx} className="flex items-center gap-2">
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                          <span className="font-medium">{st.step}:</span>
                          <span className="text-slate-600 dark:text-slate-300">{st.detail}</span>
                        </div>
                      ))}
                    </div>
                    {resolutionResult.affected_orders?.length > 0 && (
                      <div className="text-[11px] text-slate-600 dark:text-slate-400">
                        <strong>Affected Orders:</strong> {resolutionResult.affected_orders.map((o: any) => `${o.order_code} (${o.shortage_qty ?? o.risk_level})`).join(", ")}
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>

        {/* Right Sidebar */}
        <div className="space-y-4">
          {/* How it works accordion */}
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden shadow-sm">
            <button
              onClick={() => setShowExplainer(!showExplainer)}
              className="w-full flex items-center justify-between p-4 text-left hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors"
            >
              <div className="flex items-center gap-2">
                <HelpCircle className="h-4 w-4 text-blue-600" />
                <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">How it works</span>
              </div>
              {showExplainer ? <ChevronUp className="h-4 w-4 text-slate-400" /> : <ChevronDown className="h-4 w-4 text-slate-400" />}
            </button>

            {showExplainer && (
              <div className="border-t border-slate-100 dark:border-slate-800 p-4 space-y-3 text-xs text-slate-600 dark:text-slate-300">
                <p>When you type a command, the AI analyzes it for <strong>7 types of ambiguity</strong>:</p>
                <div className="grid grid-cols-1 gap-1.5">
                  {[
                    "Vague Reference — 'important', 'critical', 'some'",
                    "Missing Quantity — 'order enough', 'get more'",
                    "Temporal — 'soon', 'later', 'quickly'",
                    "Scope — 'all orders', 'everything'",
                    "Action — 'handle it', 'take care of'",
                    "Reference — 'those materials', 'that order'",
                    "Intent — question vs. action request",
                  ].map((item) => (
                    <div key={item} className="flex items-start gap-2 rounded-md bg-slate-50 dark:bg-slate-800 px-2.5 py-1.5">
                      <ShieldAlert className="h-3 w-3 text-amber-500 shrink-0 mt-0.5" />
                      <span>{item}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Uncertainty thresholds */}
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden shadow-sm">
            <div className="px-4 py-3 border-b border-slate-100 dark:border-slate-800">
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Uncertainty Thresholds</h3>
            </div>
            <div className="p-4 space-y-2.5">
              <div className="rounded-lg border border-emerald-200 dark:border-emerald-800 bg-emerald-50/60 dark:bg-emerald-950/30 p-3">
                <div className="flex items-center gap-2">
                  <div className="h-3 w-3 rounded-full bg-emerald-500" />
                  <span className="font-semibold text-xs text-emerald-700 dark:text-emerald-300">0 – 30: Safe to proceed</span>
                </div>
                <p className="mt-1 text-[11px] text-slate-500">Instructions are clear. No clarification needed.</p>
              </div>
              <div className="rounded-lg border border-amber-200 dark:border-amber-800 bg-amber-50/60 dark:bg-amber-950/30 p-3">
                <div className="flex items-center gap-2">
                  <div className="h-3 w-3 rounded-full bg-amber-500" />
                  <span className="font-semibold text-xs text-amber-700 dark:text-amber-300">31 – 60: Use context or ask</span>
                </div>
                <p className="mt-1 text-[11px] text-slate-500">AI tries business context first, then asks if still unsure.</p>
              </div>
              <div className="rounded-lg border border-red-200 dark:border-red-800 bg-red-50/60 dark:bg-red-950/30 p-3">
                <div className="flex items-center gap-2">
                  <div className="h-3 w-3 rounded-full bg-red-500" />
                  <span className="font-semibold text-xs text-red-700 dark:text-red-300">61 – 100: Must clarify</span>
                </div>
                <p className="mt-1 text-[11px] text-slate-500">Too risky — human must choose the correct meaning before any action.</p>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* History Table */}
      <Card
        title={
          <div className="flex items-center gap-2">
            <span>Resolution History</span>
            <span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-[11px] font-normal text-slate-600 dark:text-slate-400">
              {filteredHistory.length} records
            </span>
          </div>
        }
        subtitle="Complete audit trail of every ambiguity detected, clarified, or corrected"
        action={
          <div className="flex items-center gap-2">
            <div className="relative">
              <Search className="h-3.5 w-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                placeholder="Search instructions..."
                value={historySearch}
                onChange={(e) => setHistorySearch(e.target.value)}
                className="pl-8 pr-3 py-1 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 w-40 focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
            </div>
            <div className="flex items-center rounded-lg border border-slate-200 dark:border-slate-700 p-0.5 bg-slate-50 dark:bg-slate-800 text-xs">
              {(["all", "pending", "resolved"] as const).map((f) => (
                <button
                  key={f}
                  onClick={() => setHistoryFilter(f)}
                  className={`px-2.5 py-1 rounded-md capitalize transition-colors ${
                    historyFilter === f
                      ? "bg-white dark:bg-slate-900 font-semibold text-slate-900 dark:text-slate-100 shadow-xs"
                      : "text-slate-500 hover:text-slate-900 dark:hover:text-slate-100"
                  }`}
                >
                  {f}
                </button>
              ))}
            </div>
          </div>
        }
      >
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                <th className="py-3 pr-3 font-semibold">Original Input</th>
                <th className="py-3 pr-3 font-semibold">Category</th>
                <th className="py-3 pr-3 font-semibold">Uncertainty</th>
                <th className="py-3 pr-3 font-semibold">Status</th>
                <th className="py-3 pr-3 font-semibold">Resolved As</th>
                <th className="py-3 font-semibold w-20">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {filteredHistory.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-8 text-center text-slate-400">
                    No ambiguity records found. Try analyzing an instruction above.
                  </td>
                </tr>
              ) : (
                filteredHistory.map((r: any) => {
                  const latest = r.clarifications?.[r.clarifications.length - 1];
                  return (
                    <tr key={r.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40 transition-colors">
                      <td className="py-3 pr-3 font-medium text-slate-800 dark:text-slate-200 max-w-xs truncate">
                        {r.original_input}
                      </td>
                      <td className="py-3 pr-3">
                        <StatusBadge status={r.ambiguity_category} />
                      </td>
                      <td className="py-3 pr-3">
                        <div className="flex items-center gap-1.5">
                          <div className="w-12 bg-slate-100 dark:bg-slate-800 rounded-full h-1.5 overflow-hidden">
                            <div
                              className={`h-1.5 rounded-full ${
                                r.uncertainty_band === "LOW"
                                  ? "bg-emerald-500"
                                  : r.uncertainty_band === "MODERATE"
                                  ? "bg-amber-500"
                                  : "bg-red-500"
                              }`}
                              style={{ width: `${r.uncertainty_score}%` }}
                            />
                          </div>
                          <span className="tabular-nums text-slate-600 dark:text-slate-300">{r.uncertainty_score}</span>
                        </div>
                      </td>
                      <td className="py-3 pr-3">
                        <StatusBadge status={r.resolution_status} />
                      </td>
                      <td className="py-3 pr-3 text-slate-600 dark:text-slate-300 max-w-xs truncate">
                        {latest ? latest.selected_interpretation : "—"}
                      </td>
                      <td className="py-3">
                        {r.detected_ambiguity && r.possible_interpretations?.length > 0 && (
                          <button
                            onClick={() => {
                              const nextOpt =
                                r.possible_interpretations.find((o: string) => o !== latest?.selected_interpretation) ||
                                r.possible_interpretations[0];
                              clarifyMut.mutate({
                                ambiguity_record_id: r.id,
                                selected_interpretation: nextOpt,
                                is_correction: Boolean(latest),
                              });
                            }}
                            className="inline-flex items-center gap-1 text-blue-600 hover:underline font-medium"
                          >
                            <Edit3 className="h-3 w-3" /> {latest ? "Correct" : "Resolve"}
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
