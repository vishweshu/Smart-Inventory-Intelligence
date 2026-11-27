import React, { useState, useRef, useEffect } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  Bot,
  CheckCircle2,
  HelpCircle,
  Send,
  Sparkles,
  X,
  Minus,
  Maximize2,
  RotateCcw,
  ShieldAlert,
  Database,
  ArrowRight,
} from "lucide-react";
import { apiFetch } from "../../lib/api";
import { StatusBadge } from "./DesignSystem";

interface ChatTurn {
  role: "user" | "assistant";
  text: string;
  needsClarification?: boolean;
  ambiguity?: any;
  structured?: any;
  providerUsed?: string;
}

const QUICK_PROMPTS = [
  "How much RM-102 is available right now?",
  "What is the cost of RM-102?",
  "Why is order ORD-1005 delayed?",
  "Which materials have critical shortages?",
  "Can we order more RM-102?",
];

export function FloatingCopilot() {
  const [isOpen, setIsOpen] = useState(false);
  const [isMinimized, setIsMinimized] = useState(false);
  const [sessionId, setSessionId] = useState<string | undefined>(undefined);
  const [input, setInput] = useState("");
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const chatEndRef = useRef<HTMLDivElement>(null);

  const { data: aiStatus } = useQuery({
    queryKey: ["ai-status"],
    queryFn: () => apiFetch<{ active_provider: string; llm_configured: boolean }>("/api/ai/status"),
  });

  useEffect(() => {
    if (isOpen && !isMinimized) {
      chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [turns, isOpen, isMinimized]);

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
        },
      ]);
    },
  });

  const sendMessage = (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || queryMut.isPending) return;
    setTurns((prev) => [...prev, { role: "user", text: trimmed }]);
    setInput("");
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
    setTurns((prev) => [...prev, { role: "user", text: `I meant: "${option}"` }]);
    queryMut.mutate({
      message: clar.original_instruction,
      resolved_instruction: clar.resolved_instruction,
      ambiguity_record_id: amb.id,
    });
  };

  const resetChat = () => {
    setTurns([]);
    setSessionId(undefined);
    setInput("");
  };

  return (
    <div className="fixed bottom-6 right-6 z-50 flex flex-col items-end">
      {/* Floating Chat Box */}
      {isOpen && !isMinimized && (
        <div className="mb-3 w-[380px] sm:w-[420px] h-[520px] rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-2xl flex flex-col overflow-hidden animate-in fade-in slide-in-from-bottom-5 duration-200">
          {/* Header */}
          <div className="bg-[#172554] text-white px-4 py-3 flex items-center justify-between shadow-sm">
            <div className="flex items-center gap-2">
              <div className="h-7 w-7 rounded-lg bg-blue-600 flex items-center justify-center">
                <Sparkles className="h-4 w-4 text-white" />
              </div>
              <div>
                <div className="text-xs font-bold leading-none flex items-center gap-1.5">
                  <span>StockPilot AI</span>
                  <span className="text-[10px] px-1.5 py-0.2 rounded-full bg-blue-500/40 text-blue-200">Copilot</span>
                </div>
                <div className="text-[11px] text-blue-200 mt-0.5">AI Assistant</div>
              </div>
            </div>

            <div className="flex items-center gap-1">
              {turns.length > 0 && (
                <button
                  onClick={resetChat}
                  title="Clear chat"
                  className="p-1 rounded-md text-blue-200 hover:text-white hover:bg-white/10"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                </button>
              )}
              <button
                onClick={() => setIsMinimized(true)}
                title="Minimize"
                className="p-1 rounded-md text-blue-200 hover:text-white hover:bg-white/10"
              >
                <Minus className="h-3.5 w-3.5" />
              </button>
              <button
                onClick={() => setIsOpen(false)}
                title="Close"
                className="p-1 rounded-md text-blue-200 hover:text-white hover:bg-white/10"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          {/* Chat Messages */}
          <div className="flex-1 overflow-y-auto p-3.5 space-y-3 text-xs">
            {turns.length === 0 ? (
              <div className="py-6 px-2 text-center">
                <div className="h-10 w-10 mx-auto rounded-xl bg-blue-50 dark:bg-blue-950 flex items-center justify-center text-blue-600 mb-2">
                  <Bot className="h-5 w-5" />
                </div>
                <h4 className="font-semibold text-slate-800 dark:text-slate-100 text-sm">
                  AI Assistant
                </h4>
                <p className="text-slate-500 text-[11px] mt-1 max-w-xs mx-auto">
                  Ask about supplier costs, material shortages, delays, or order proposals in plain English.
                </p>

                <div className="mt-4 space-y-1.5 text-left">
                  <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider block">
                    Quick suggestions:
                  </span>
                  {QUICK_PROMPTS.map((p) => (
                    <button
                      key={p}
                      onClick={() => sendMessage(p)}
                      className="w-full rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/60 p-2 text-[11px] text-slate-700 dark:text-slate-200 hover:border-blue-400 hover:bg-blue-50/50 text-left transition-colors flex items-center justify-between group"
                    >
                      <span className="truncate pr-1">{p}</span>
                      <ArrowRight className="h-3 w-3 text-slate-400 group-hover:text-blue-500 shrink-0" />
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              turns.map((t, idx) => (
                <div
                  key={idx}
                  className={`flex ${t.role === "user" ? "justify-end" : "justify-start"}`}
                >
                  <div
                    className={`max-w-[88%] rounded-xl px-3 py-2 text-xs ${
                      t.role === "user"
                        ? "bg-[#172554] text-white rounded-br-none"
                        : "border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-800 dark:text-slate-100 rounded-bl-none"
                    }`}
                  >
                    <div className="whitespace-pre-wrap leading-relaxed">{t.text}</div>

                    {/* Clarification prompt inside floating widget */}
                    {t.needsClarification && t.ambiguity && (
                      <div className="mt-2.5 rounded-lg border border-amber-300 bg-amber-50 dark:bg-amber-950/60 p-2 text-[11px] text-amber-900 dark:text-amber-200 space-y-1.5">
                        <div className="font-semibold flex items-center gap-1 text-amber-700 dark:text-amber-400">
                          <ShieldAlert className="h-3.5 w-3.5" />
                          <span>Clarification Required</span>
                        </div>
                        <p>{t.ambiguity.clarification_question || "Which one did you mean?"}</p>
                        <div className="space-y-1 mt-1">
                          {(t.ambiguity.possible_interpretations || []).map((opt: string, oi: number) => (
                            <button
                              key={oi}
                              onClick={() => void handleClarifyOption(t.ambiguity, opt)}
                              className="w-full text-left rounded border border-amber-200 dark:border-amber-800 bg-white dark:bg-slate-900 px-2 py-1 text-[11px] font-medium hover:border-blue-500 hover:text-blue-600 transition-colors"
                            >
                              • {opt}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Proposal badge if created */}
                    {t.structured?.proposal_created && (
                      <div className="mt-2 rounded bg-emerald-50 dark:bg-emerald-950/50 border border-emerald-200 p-1.5 text-[10px] text-emerald-700 dark:text-emerald-300 flex items-center justify-between">
                        <span>Created {t.structured.proposal_created.proposal_code}</span>
                        <Link to="/purchase-orders" className="underline font-semibold ml-1">
                          Review PO →
                        </Link>
                      </div>
                    )}
                  </div>
                </div>
              ))
            )}

            {queryMut.isPending && (
              <div className="flex items-center gap-1.5 text-slate-400 text-xs py-1">
                <Bot className="h-4 w-4 animate-spin text-blue-600" />
                <span>Checking live inventory database...</span>
              </div>
            )}
            <div ref={chatEndRef} />
          </div>

          {/* Input Footer */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage(input);
            }}
            className="p-2.5 border-t border-slate-100 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-800/40 flex gap-1.5"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask me anything (cost, stock, orders)..."
              className="flex-1 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={queryMut.isPending || !input.trim()}
              className="h-8 w-8 rounded-xl bg-[#172554] hover:bg-blue-700 text-white flex items-center justify-center shrink-0 disabled:opacity-50 transition-colors"
            >
              <Send className="h-3.5 w-3.5" />
            </button>
          </form>
        </div>
      )}

      {/* Floating Trigger Button (Bottom-Right Corner) */}
      <button
        onClick={() => {
          if (isMinimized) {
            setIsMinimized(false);
          } else {
            setIsOpen((v) => !v);
          }
        }}
        className="group flex items-center gap-2.5 rounded-full bg-[#172554] hover:bg-[#1E3A8A] text-white px-4 py-3 shadow-xl hover:shadow-2xl transition-all duration-200 hover:scale-105 active:scale-95 border border-white/10"
        title="Open StockPilot AI Assistant"
      >
        <span className="relative flex h-3 w-3">
          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-blue-400 opacity-75" />
          <span className="relative inline-flex rounded-full h-3 w-3 bg-blue-500" />
        </span>
        <Sparkles className="h-4 w-4 text-amber-300" />
        <span className="text-xs font-bold tracking-wide">Ask Me Anything</span>
      </button>
    </div>
  );
}
