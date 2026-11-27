import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, Play, Send, ShieldCheck, Sparkles } from "lucide-react";
import { ErrorState, LoadingState, PageHeader, StatusBadge } from "../components/ui";
import { apiRequest, formatDateTimeShort } from "../services/api";

const SAMPLE_QUESTIONS = [
  "Which orders are likely to miss their CRD?",
  "Which raw material will run out first?",
  "Why is order ORD-1024 at risk?",
  "What should procurement purchase today?",
  "Which supplier has the worst delivery performance?",
  "What happens if supplier delays delivery by 5 days?",
  "Give me today's operations briefing.",
];

export const AgentsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<Array<{ role: "user" | "assistant"; text: string; meta?: any }>>([]);

  const { data: agents, isLoading, error, refetch } = useQuery({
    queryKey: ["agents"],
    queryFn: () => apiRequest<any[]>("/agents"),
  });

  const runMutation = useMutation({
    mutationFn: () => apiRequest("/agents/run", { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries(),
  });

  const copilotMutation = useMutation({
    mutationFn: (q: string) =>
      apiRequest<any>("/agents/copilot", { method: "POST", body: JSON.stringify({ question: q }) }),
    onSuccess: (res) => {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: res.answer,
          meta: {
            source_records: res.source_records,
            confidence: res.confidence,
            provider: res.provider,
            recommended_actions: res.recommended_actions,
          },
        },
      ]);
    },
  });

  const submitQuestion = (qText: string) => {
    const trimmed = qText.trim();
    if (!trimmed) return;
    setMessages((prev) => [...prev, { role: "user", text: trimmed }]);
    setQuestion("");
    copilotMutation.mutate(trimmed);
  };

  if (isLoading) return <LoadingState label="Loading multi-agent telemetry..." />;
  if (error) return <ErrorState message={(error as Error).message} onRetry={() => refetch()} />;

  return (
    <div className="space-y-5">
      <PageHeader
        title="AI Agent Center & STOCKPILOT COPILOT"
        subtitle="6 specialized tool-grounded agents (READ & RECOMMEND only — human approval strictly required for POs)"
        actions={
          <button
            onClick={() => runMutation.mutate()}
            disabled={runMutation.isPending}
            className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-xs font-medium text-white flex items-center gap-1.5"
          >
            <Play className="h-3.5 w-3.5" />
            {runMutation.isPending ? "Running 6 Agents..." : "Execute All 6 Agents"}
          </button>
        }
      />

      {/* Six Agent Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {(agents || []).map((ag) => (
          <div key={ag.agent_name} className="panel p-4 flex flex-col justify-between space-y-3">
            <div>
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <div className="h-7 w-7 rounded-lg bg-blue-500/15 border border-blue-500/30 flex items-center justify-center">
                    <Bot className="h-4 w-4 text-blue-400" />
                  </div>
                  <h3 className="text-xs font-bold text-white">{ag.agent_name}</h3>
                </div>
                <StatusBadge status={ag.status} />
              </div>

              <div className="grid grid-cols-2 gap-2 my-3 text-xs">
                <div className="p-2 rounded bg-[#090E1B] border border-[#1B253B]">
                  <div className="text-[10px] text-slate-400">Issues Detected</div>
                  <div className="font-mono font-bold text-amber-400">{ag.issues_detected}</div>
                </div>
                <div className="p-2 rounded bg-[#090E1B] border border-[#1B253B]">
                  <div className="text-[10px] text-slate-400">Recommendations</div>
                  <div className="font-mono font-bold text-cyan-400">{ag.recommendations_generated}</div>
                </div>
              </div>

              <p className="text-xs text-slate-300 leading-relaxed">{ag.summary}</p>

              {ag.recent_activity?.length > 0 && (
                <div className="mt-3 space-y-1.5">
                  <div className="text-[10px] uppercase tracking-wider text-slate-500 font-semibold">
                    Recent Findings
                  </div>
                  {ag.recent_activity.slice(0, 2).map((act: any, idx: number) => (
                    <div key={idx} className="p-2 rounded bg-[#090E1B] border border-[#1B253B] text-[11px] text-slate-300">
                      <span className="font-mono text-cyan-400">{act.entity_id}:</span> {act.text}
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="pt-2 border-t border-[#1B253B] flex items-center justify-between text-[10px] text-slate-500 font-mono">
              <span>Last run: {formatDateTimeShort(ag.last_execution)}</span>
              <span className="text-emerald-400">READ ONLY</span>
            </div>
          </div>
        ))}
      </div>

      {/* STOCKPILOT COPILOT Grounded Conversational Interface */}
      <div className="panel p-4 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-[#1B253B] pb-3">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-cyan-400" />
            <h2 className="text-sm font-bold text-white">STOCKPILOT COPILOT</h2>
            <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 flex items-center gap-1">
              <ShieldCheck className="h-3 w-3" /> Tool-Grounded • Zero Hallucinated Numbers
            </span>
          </div>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {SAMPLE_QUESTIONS.map((q) => (
            <button
              key={q}
              onClick={() => submitQuestion(q)}
              className="px-2.5 py-1 rounded-full bg-[#090E1B] hover:bg-[#141D33] border border-[#1E2B45] text-[11px] text-slate-300 transition"
            >
              {q}
            </button>
          ))}
        </div>

        <div className="bg-[#080D1A] border border-[#1B253B] rounded-lg p-3 min-h-[220px] max-h-[380px] overflow-y-auto space-y-3">
          {messages.length === 0 ? (
            <div className="text-xs text-slate-500 text-center py-10">
              Ask STOCKPILOT COPILOT any operational question above. Answers cite exact database orders, SKUs, dates, and INR figures.
            </div>
          ) : (
            messages.map((m, idx) => (
              <div key={idx} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
                <div
                  className={`max-w-3xl rounded-lg p-3 text-xs space-y-2 ${
                    m.role === "user"
                      ? "bg-blue-600/20 border border-blue-500/30 text-blue-100"
                      : "bg-[#0F172A] border border-[#1E2B45] text-slate-200"
                  }`}
                >
                  <div className="whitespace-pre-line leading-relaxed">{m.text}</div>
                  {m.meta && (
                    <div className="pt-2 border-t border-[#1B253B] flex flex-wrap items-center gap-2 text-[10px] font-mono text-slate-400">
                      <span className="text-emerald-400">Confidence: {m.meta.confidence}</span>
                      <span>• Provider: {m.meta.provider}</span>
                      {m.meta.source_records?.slice(0, 4).map((sr: any, i: number) => (
                        <span key={i} className="px-1.5 py-0.5 rounded bg-[#090E1B] border border-[#1B253B] text-cyan-300">
                          {sr.type}:{sr.id}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))
          )}
          {copilotMutation.isPending && (
            <div className="text-xs text-cyan-400 font-mono">Querying backend engines...</div>
          )}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            submitQuestion(question);
          }}
          className="flex gap-2"
        >
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask about ORD-1024, stock-out dates, supplier delays, or today's procurement priorities..."
            className="flex-1 px-3 py-2 rounded-lg bg-[#090E1B] border border-[#1B253B] text-xs text-white focus:outline-none focus:border-blue-500"
          />
          <button
            type="submit"
            disabled={copilotMutation.isPending}
            className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-xs font-semibold text-white flex items-center gap-1.5"
          >
            <Send className="h-3.5 w-3.5" /> Ask
          </button>
        </form>
      </div>
    </div>
  );
};
