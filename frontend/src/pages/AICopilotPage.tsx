import React, { useState, useRef, useEffect, useMemo } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  Bot,
  CheckCircle2,
  HelpCircle,
  Send,
  Sparkles,
  MessageSquare,
  Zap,
  ShieldAlert,
  Lightbulb,
  ArrowRight,
  Copy,
  RotateCcw,
  ChevronDown,
  Clock,
  Database,
  Search,
} from "lucide-react";
import { apiFetch } from "../lib/api";
import { Button, Card, PageHeader, StatusBadge, InfoTooltip } from "../components/ui/DesignSystem";

interface ChatTurn {
  role: "user" | "assistant";
  text: string;
  needsClarification?: boolean;
  ambiguity?: any;
  structured?: any;
  providerUsed?: string;
  timestamp?: Date;
}

const PROMPT_CATEGORIES = [
  {
    label: "Inventory Lookups",
    icon: Database,
    color: "text-blue-600 bg-blue-50 dark:bg-blue-950/40",
    prompts: [
      "How much RM-102 is available right now?",
      "Which materials are at risk of running out?",
      "Show me items below safety stock level.",
    ],
  },
  {
    label: "Order & Delivery",
    icon: Clock,
    color: "text-amber-600 bg-amber-50 dark:bg-amber-950/40",
    prompts: [
      "Why is order ORD-1005 delayed?",
      "Which orders may miss their delivery date?",
      "What happens if a supplier delivery is delayed by five days?",
    ],
  },
  {
    label: "Smart Actions",
    icon: Zap,
    color: "text-emerald-600 bg-emerald-50 dark:bg-emerald-950/40",
    prompts: [
      "Can we order more RM-102?",
      "Order enough RM-102 for production.",
      "Prioritize the urgent orders.",
    ],
  },
  {
    label: "Supplier Intelligence",
    icon: Search,
    color: "text-purple-600 bg-purple-50 dark:bg-purple-950/40",
    prompts: [
      "Which supplier has the most late deliveries?",
      "Compare on-time rates across suppliers.",
    ],
  },
];

export function AICopilotPage() {
  const [sessionId, setSessionId] = useState<string | undefined>(undefined);
  const [input, setInput] = useState("");
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [showSuggestions, setShowSuggestions] = useState(true);
  const chatEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const { data: aiStatus } = useQuery({
    queryKey: ["ai-status"],
    queryFn: () => apiFetch<{ active_provider: string; llm_configured: boolean }>("/api/ai/status"),
  });

  // Auto-scroll chat to bottom
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns]);

  const queryMut = useMutation({
    mutationFn: (payload: { message: string; resolved_instruction?: string; ambiguity_record_id?: number }) =>
      apiFetch<any>("/api/copilot/query", {
        method: "POST",
        body: JSON.stringify({ ...payload, session_id: sessionId }),
      }),
    onSuccess: (res) => {
      setSessionId(res.session_id);
      setTurns((prev) => [
        ...prev,
        {
          role: "assistant",
          text: res.response.summary,
          needsClarification: res.needs_clarification,
          ambiguity: res.ambiguity,
          structured: res.response,
          providerUsed: res.provider_used,
          timestamp: new Date(),
        },
      ]);
    },
  });

  const sendMessage = (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || queryMut.isPending) return;
    setTurns((prev) => [...prev, { role: "user", text: trimmed, timestamp: new Date() }]);
    setInput("");
    setShowSuggestions(false);
    queryMut.mutate({ message: trimmed });
  };

  const handleClarifyOption = async (amb: any, option: string) => {
    const clar = await apiFetch<any>("/api/ambiguity/clarify", {
      method: "POST",
      body: JSON.stringify({
        ambiguity_record_id: amb.id,
        selected_interpretation: option,
      }),
    });
    setTurns((prev) => [...prev, { role: "user", text: `I meant: "${option}"`, timestamp: new Date() }]);
    queryMut.mutate({
      message: clar.original_instruction,
      resolved_instruction: clar.resolved_instruction,
      ambiguity_record_id: amb.id,
    });
  };

  const resetConversation = () => {
    setTurns([]);
    setSessionId(undefined);
    setShowSuggestions(true);
    setInput("");
  };

  const copyToClipboard = (text: string) => {
    void navigator.clipboard.writeText(text);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Assistant"
        description="Ask questions about your factory inventory, material costs, order delivery risks, and suppliers in plain English. The AI retrieves real data from your database — it never guesses."
        actions={
          <div className="flex items-center gap-2">
            {turns.length > 0 && (
              <Button variant="ghost" size="sm" onClick={resetConversation}>
                <RotateCcw className="h-3.5 w-3.5" />
                New conversation
              </Button>
            )}
            <span className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs font-medium flex items-center gap-1.5">
              <span className={`h-2 w-2 rounded-full ${aiStatus?.llm_configured ? "bg-emerald-500" : "bg-amber-500"}`} />
              {aiStatus?.active_provider || "local-deterministic"}
            </span>
          </div>
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-5">
        {/* Main Chat Area */}
        <div className="lg:col-span-3 flex flex-col rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-sm overflow-hidden">
          {/* Chat Messages */}
          <div className="flex-1 overflow-y-auto max-h-[560px] p-5 space-y-5">
            {/* Welcome state */}
            {turns.length === 0 && (
              <div className="flex flex-col items-center justify-center py-8">
                <div className="h-14 w-14 rounded-2xl bg-gradient-to-br from-blue-500 to-indigo-600 flex items-center justify-center mb-4 shadow-lg">
                  <Bot className="h-7 w-7 text-white" />
                </div>
                <h3 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
                  How can I help with your supply chain?
                </h3>
                <p className="mt-1.5 text-sm text-slate-500 max-w-md text-center">
                  I can look up inventory levels, explain order delays, check supplier performance, and even create purchase order proposals — all grounded in your real data.
                </p>

                {/* Capability pills */}
                <div className="flex flex-wrap justify-center gap-2 mt-5">
                  {[
                    { icon: Database, label: "Live database lookups" },
                    { icon: ShieldAlert, label: "Ambiguity detection" },
                    { icon: Lightbulb, label: "Smart recommendations" },
                    { icon: MessageSquare, label: "Clarification questions" },
                  ].map((cap) => (
                    <span
                      key={cap.label}
                      className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-1.5 text-xs text-slate-600 dark:text-slate-300"
                    >
                      <cap.icon className="h-3.5 w-3.5 text-blue-500" />
                      {cap.label}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Conversation turns */}
            {turns.map((t, idx) => (
              <div key={idx} className={`flex ${t.role === "user" ? "justify-end" : "justify-start"}`}>
                <div className={`max-w-[85%] ${t.role === "user" ? "" : "flex gap-3"}`}>
                  {/* Assistant avatar */}
                  {t.role === "assistant" && (
                    <div className="shrink-0 mt-0.5">
                      <div className="h-7 w-7 rounded-lg bg-gradient-to-br from-blue-500 to-indigo-600 flex items-center justify-center">
                        <Bot className="h-4 w-4 text-white" />
                      </div>
                    </div>
                  )}

                  <div className="flex-1">
                    <div
                      className={`rounded-xl px-4 py-3 text-sm ${
                        t.role === "user"
                          ? "bg-[#172554] text-white rounded-br-sm"
                          : "border border-slate-200 dark:border-slate-700 bg-slate-50/80 dark:bg-slate-800/70 text-slate-800 dark:text-slate-100 rounded-bl-sm"
                      }`}
                    >
                      <div className="whitespace-pre-wrap leading-relaxed">{t.text}</div>

                      {/* Ambiguity clarification inline */}
                      {t.needsClarification && t.ambiguity && (
                        <div className="mt-3 rounded-lg border border-amber-300 dark:border-amber-700 bg-amber-50/90 dark:bg-amber-950/50 p-3.5">
                          <div className="flex items-center gap-2 text-amber-700 dark:text-amber-400 font-semibold text-xs mb-2">
                            <ShieldAlert className="h-4 w-4" />
                            <span>I need clarification before proceeding</span>
                          </div>

                          <div className="text-xs text-slate-600 dark:text-slate-300 mb-1 flex items-center gap-2">
                            <StatusBadge status={t.ambiguity.ambiguity_category} />
                            <span className="text-slate-400">
                              Uncertainty: {t.ambiguity.uncertainty_score}/100
                            </span>
                          </div>

                          {t.ambiguity.unclear_phrase && (
                            <p className="text-xs text-slate-500 mb-2">
                              Unclear phrase: <code className="rounded bg-amber-100 dark:bg-amber-900/60 px-1.5 py-0.5 text-amber-700 dark:text-amber-300 font-medium">{t.ambiguity.unclear_phrase}</code>
                            </p>
                          )}

                          <p className="text-sm font-medium text-slate-800 dark:text-slate-200 mb-3">
                            {t.ambiguity.clarification_question || "Which of these did you mean?"}
                          </p>

                          <div className="space-y-2">
                            {(t.ambiguity.possible_interpretations || []).map((opt: string, oIdx: number) => (
                              <button
                                key={oIdx}
                                onClick={() => void handleClarifyOption(t.ambiguity, opt)}
                                className="w-full text-left rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3.5 py-2.5 hover:border-blue-400 hover:bg-blue-50/50 dark:hover:bg-blue-950/30 transition-all flex items-center gap-2 group"
                              >
                                <span className="h-5 w-5 rounded-full border-2 border-slate-300 group-hover:border-blue-500 flex items-center justify-center shrink-0 transition-colors">
                                  <span className="h-2 w-2 rounded-full bg-transparent group-hover:bg-blue-500 transition-colors" />
                                </span>
                                <span className="text-xs font-medium text-slate-700 dark:text-slate-200">{opt}</span>
                              </button>
                            ))}
                          </div>
                        </div>
                      )}

                      {/* Structured response (non-ambiguous) */}
                      {!t.needsClarification && t.structured && (
                        <div className="mt-3 border-t border-slate-200 dark:border-slate-700 pt-3 space-y-2.5">
                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                            {t.structured.what_happened && (
                              <div className="rounded-lg bg-white dark:bg-slate-900 border border-slate-100 dark:border-slate-700 p-2.5">
                                <div className="text-[10px] uppercase tracking-wider font-semibold text-slate-400 mb-0.5">What happened</div>
                                <div className="text-xs text-slate-700 dark:text-slate-200">{t.structured.what_happened}</div>
                              </div>
                            )}
                            {t.structured.why_it_happened && (
                              <div className="rounded-lg bg-white dark:bg-slate-900 border border-slate-100 dark:border-slate-700 p-2.5">
                                <div className="text-[10px] uppercase tracking-wider font-semibold text-slate-400 mb-0.5">Root cause</div>
                                <div className="text-xs text-slate-700 dark:text-slate-200">{t.structured.why_it_happened}</div>
                              </div>
                            )}
                            {t.structured.recommended_action && (
                              <div className="rounded-lg bg-blue-50/70 dark:bg-blue-950/30 border border-blue-100 dark:border-blue-900 p-2.5">
                                <div className="text-[10px] uppercase tracking-wider font-semibold text-blue-500 mb-0.5">Recommended action</div>
                                <div className="text-xs text-slate-700 dark:text-slate-200">{t.structured.recommended_action}</div>
                              </div>
                            )}
                            {t.structured.expected_impact && (
                              <div className="rounded-lg bg-emerald-50/70 dark:bg-emerald-950/30 border border-emerald-100 dark:border-emerald-900 p-2.5">
                                <div className="text-[10px] uppercase tracking-wider font-semibold text-emerald-500 mb-0.5">Expected impact</div>
                                <div className="text-xs text-slate-700 dark:text-slate-200">{t.structured.expected_impact}</div>
                              </div>
                            )}
                          </div>

                          {t.structured.assumptions_uncertainty && (
                            <div className="text-[11px] text-slate-400 flex items-center gap-1.5">
                              <HelpCircle className="h-3 w-3" />
                              <span>{t.structured.assumptions_uncertainty}</span>
                            </div>
                          )}

                          {t.structured.tool_calls?.length > 0 && (
                            <div className="flex flex-wrap gap-1">
                              {t.structured.tool_calls.map((tool: string, ti: number) => (
                                <span key={ti} className="inline-flex items-center gap-1 rounded-md bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-[10px] font-medium text-slate-500">
                                  <Database className="h-2.5 w-2.5" />
                                  {tool}
                                </span>
                              ))}
                            </div>
                          )}

                          {t.structured.proposal_created && (
                            <div className="mt-2 flex items-center justify-between gap-2 rounded-lg bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800 px-3.5 py-2.5 text-[#16A34A]">
                              <div className="flex items-center gap-2">
                                <CheckCircle2 className="h-4 w-4" />
                                <span className="text-xs font-medium">
                                  Created Proposal <strong>{t.structured.proposal_created.proposal_code}</strong> ({t.structured.proposal_created.status})
                                </span>
                              </div>
                              <Link to="/purchase-orders" className="text-xs underline font-semibold hover:text-emerald-700">
                                Review in Purchase Orders →
                              </Link>
                            </div>
                          )}
                        </div>
                      )}
                    </div>

                    {/* Message actions */}
                    {t.role === "assistant" && !t.needsClarification && (
                      <div className="flex items-center gap-2 mt-1.5 ml-1">
                        <button onClick={() => copyToClipboard(t.text)} className="text-[11px] text-slate-400 hover:text-slate-600 flex items-center gap-1">
                          <Copy className="h-3 w-3" /> Copy
                        </button>
                        {t.timestamp && (
                          <span className="text-[10px] text-slate-300">
                            {t.timestamp.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            ))}

            {/* Typing indicator */}
            {queryMut.isPending && (
              <div className="flex justify-start">
                <div className="flex gap-3">
                  <div className="shrink-0 mt-0.5">
                    <div className="h-7 w-7 rounded-lg bg-gradient-to-br from-blue-500 to-indigo-600 flex items-center justify-center">
                      <Bot className="h-4 w-4 text-white" />
                    </div>
                  </div>
                  <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-4 py-3">
                    <div className="flex items-center gap-1.5">
                      <div className="h-2 w-2 rounded-full bg-blue-400 animate-bounce" style={{ animationDelay: "0ms" }} />
                      <div className="h-2 w-2 rounded-full bg-blue-400 animate-bounce" style={{ animationDelay: "150ms" }} />
                      <div className="h-2 w-2 rounded-full bg-blue-400 animate-bounce" style={{ animationDelay: "300ms" }} />
                    </div>
                  </div>
                </div>
              </div>
            )}

            <div ref={chatEndRef} />
          </div>

          {/* Input bar */}
          <div className="border-t border-slate-100 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                sendMessage(input);
              }}
              className="flex gap-2"
            >
              <input
                ref={inputRef}
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Ask about inventory, orders, suppliers, or enter an instruction..."
                className="flex-1 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-4 py-2.5 text-sm focus:border-blue-400 focus:bg-white dark:focus:bg-slate-900 focus:outline-none focus:ring-1 focus:ring-blue-200 transition-all"
              />
              <Button type="submit" loading={queryMut.isPending} className="rounded-xl px-4">
                <Send className="h-4 w-4" />
              </Button>
            </form>

            <p className="text-[10px] text-slate-400 mt-2 text-center">
              All answers are retrieved from your live database. The AI never fabricates inventory figures or order statuses.
            </p>
          </div>
        </div>

        {/* Right Sidebar: Categorized Prompts */}
        <div className="space-y-4">
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden shadow-sm">
            <div className="px-4 py-3 border-b border-slate-100 dark:border-slate-800">
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Try asking</h3>
              <p className="text-[11px] text-slate-400 mt-0.5">Click any prompt to send it instantly</p>
            </div>

            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {PROMPT_CATEGORIES.map((cat) => (
                <div key={cat.label} className="p-3">
                  <div className="flex items-center gap-2 mb-2">
                    <div className={`h-6 w-6 rounded-md flex items-center justify-center ${cat.color}`}>
                      <cat.icon className="h-3.5 w-3.5" />
                    </div>
                    <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">{cat.label}</span>
                  </div>
                  <div className="space-y-1">
                    {cat.prompts.map((p) => (
                      <button
                        key={p}
                        onClick={() => sendMessage(p)}
                        className="w-full rounded-lg border border-transparent hover:border-slate-200 dark:hover:border-slate-700 p-2 text-left text-xs text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors flex items-start gap-2 group"
                      >
                        <ArrowRight className="h-3 w-3 text-slate-300 group-hover:text-blue-500 shrink-0 mt-0.5 transition-colors" />
                        <span>{p}</span>
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* AI Safety Card */}
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-gradient-to-b from-slate-50 to-white dark:from-slate-900 dark:to-slate-900 p-4 shadow-sm">
            <div className="flex items-center gap-2 mb-2">
              <ShieldAlert className="h-4 w-4 text-blue-600" />
              <span className="text-xs font-semibold text-slate-900 dark:text-slate-100">AI Safety Promise</span>
            </div>
            <ul className="space-y-2 text-[11px] text-slate-500 dark:text-slate-400">
              <li className="flex items-start gap-2">
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500 shrink-0 mt-0.5" />
                <span>Numbers always come from your actual database records</span>
              </li>
              <li className="flex items-start gap-2">
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500 shrink-0 mt-0.5" />
                <span>When something is unclear, the AI asks you instead of guessing</span>
              </li>
              <li className="flex items-start gap-2">
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500 shrink-0 mt-0.5" />
                <span>No purchase order is created without your explicit approval</span>
              </li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}
