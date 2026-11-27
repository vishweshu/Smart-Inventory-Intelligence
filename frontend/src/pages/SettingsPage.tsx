import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Cpu, Database, Lock, Radio } from "lucide-react";
import { ErrorState, LoadingState, PageHeader, StatusBadge } from "../components/ui";
import { apiRequest } from "../services/api";

export const SettingsPage: React.FC = () => {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["system-settings"],
    queryFn: () => apiRequest<any>("/admin/settings"),
  });

  if (isLoading) return <LoadingState label="Loading platform configuration..." />;
  if (error) return <ErrorState message={(error as Error).message} onRetry={() => refetch()} />;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Platform Settings & AI Governance"
        subtitle="Interchangeable AI provider, streaming architecture, database backend, and hard security policies"
      />

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="panel p-4 space-y-3 text-xs">
          <div className="flex items-center gap-2 font-semibold uppercase tracking-wider text-cyan-400">
            <Database className="h-4 w-4" /> Infrastructure & Streaming
          </div>
          <div className="space-y-2">
            <div className="flex justify-between py-1.5 border-b border-[#1B253B]">
              <span className="text-slate-400">Database Backend</span>
              <span className="font-mono text-white">{data.database_backend}</span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-[#1B253B]">
              <span className="text-slate-400">Event Stream Driver</span>
              <span className="font-mono text-cyan-300">{data.stream_backend?.backend}</span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-[#1B253B]">
              <span className="text-slate-400">Currency</span>
              <span className="font-mono text-white">{data.currency}</span>
            </div>
            <div className="flex justify-between py-1.5">
              <span className="text-slate-400">Stale Feed Threshold</span>
              <span className="font-mono text-amber-300">{data.inventory_feed_stale_minutes} minutes</span>
            </div>
          </div>
        </div>

        <div className="panel p-4 space-y-3 text-xs">
          <div className="flex items-center gap-2 font-semibold uppercase tracking-wider text-blue-400">
            <Cpu className="h-4 w-4" /> AI & LLM Interchangeable Layer
          </div>
          <div className="space-y-2">
            <div className="flex justify-between py-1.5 border-b border-[#1B253B]">
              <span className="text-slate-400">Active Provider</span>
              <span className="font-mono text-white uppercase">{data.llm_provider}</span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-[#1B253B]">
              <span className="text-slate-400">Ollama Local Model</span>
              <span className="font-mono text-slate-300">{data.ollama_model}</span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-[#1B253B]">
              <span className="text-slate-400">OpenAI-Compatible Model</span>
              <span className="font-mono text-slate-300">{data.openai_model}</span>
            </div>
            <div className="flex justify-between py-1.5">
              <span className="text-slate-400">Deterministic Engine Isolation</span>
              <StatusBadge status="ACTIVE" />
            </div>
          </div>
        </div>

        <div className="panel p-4 md:col-span-2 space-y-3 text-xs">
          <div className="flex items-center gap-2 font-semibold uppercase tracking-wider text-emerald-400">
            <Lock className="h-4 w-4" /> Hard Security & Human-in-the-Loop Enforcements
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="p-3 rounded bg-[#090E1B] border border-[#1B253B]">
              <div className="text-slate-400">Human PO Approval Gate</div>
              <div className="font-mono font-bold text-emerald-400 mt-1">ENFORCED (BACKEND RBAC)</div>
            </div>
            <div className="p-3 rounded bg-[#090E1B] border border-[#1B253B]">
              <div className="text-slate-400">Autonomous AI PO Creation</div>
              <div className="font-mono font-bold text-red-400 mt-1">BLOCKED</div>
            </div>
            <div className="p-3 rounded bg-[#090E1B] border border-[#1B253B]">
              <div className="text-slate-400">Autonomous Supplier Emails</div>
              <div className="font-mono font-bold text-red-400 mt-1">BLOCKED (DRAFT ONLY)</div>
            </div>
          </div>
          <div className="flex items-center gap-2 text-slate-400 pt-1">
            <Radio className="h-3.5 w-3.5 text-cyan-400" />
            <span>Kafka Migration Ready: EventBus interface supports drop-in replacement via STREAM_BACKEND=kafka.</span>
          </div>
        </div>
      </div>
    </div>
  );
};
