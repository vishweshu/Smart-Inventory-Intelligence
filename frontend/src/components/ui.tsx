import React from "react";

export const StatusBadge: React.FC<{ status: string }> = ({ status }) => {
  const s = (status || "").toUpperCase();
  let cls = "bg-slate-800 text-slate-300 border-slate-700";

  if (["HEALTHY", "GREEN", "FULL", "PROCESSED", "ONLINE", "OPERATIONAL", "RESOLVED", "CONVERTED", "APPROVED", "ACTIVE", "MATCHED", "SENT_MANUAL"].includes(s)) {
    cls = "bg-emerald-500/10 text-emerald-400 border-emerald-500/30";
  } else if (["LOW", "YELLOW", "PARTIAL", "PENDING_APPROVAL", "IN_TRANSIT", "ACKNOWLEDGED", "MEDIUM", "REPLAYED"].includes(s)) {
    cls = "bg-amber-500/10 text-amber-400 border-amber-500/30";
  } else if (["ORANGE", "HIGH", "DELAYED", "DUPLICATE"].includes(s)) {
    cls = "bg-orange-500/10 text-orange-400 border-orange-500/30";
  } else if (["CRITICAL", "RED", "OUT_OF_STOCK", "SHORTAGE", "FAILED", "QUARANTINED", "STALE", "REJECTED"].includes(s)) {
    cls = "bg-red-500/10 text-red-400 border-red-500/30";
  } else if (["CONFIRMED", "CONFIRMED_LOCKED"].includes(s)) {
    cls = "bg-blue-500/10 text-blue-400 border-blue-500/30";
  }

  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded border text-[11px] font-medium tracking-wide ${cls}`}>
      {status.replace(/_/g, " ")}
    </span>
  );
};

export const PageHeader: React.FC<{
  title: string;
  subtitle: string;
  actions?: React.ReactNode;
}> = ({ title, subtitle, actions }) => (
  <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-5">
    <div>
      <h1 className="text-xl font-semibold tracking-tight text-white">{title}</h1>
      <p className="text-xs text-slate-400 mt-0.5">{subtitle}</p>
    </div>
    {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
  </div>
);

export const LoadingState: React.FC<{ label?: string }> = ({ label = "Loading operational telemetry..." }) => (
  <div className="panel p-8 flex items-center justify-center text-sm text-slate-400 gap-3">
    <span className="h-2.5 w-2.5 rounded-full bg-cyan-400 animate-pulse" />
    <span>{label}</span>
  </div>
);

export const ErrorState: React.FC<{ message: string; onRetry?: () => void }> = ({ message, onRetry }) => (
  <div className="panel p-6 border-red-500/30 bg-red-950/10 text-sm text-red-300 flex items-center justify-between gap-4">
    <div>
      <p className="font-semibold text-red-400">Operation Failed</p>
      <p className="text-xs text-red-300/80 mt-1">{message}</p>
    </div>
    {onRetry && (
      <button onClick={onRetry} className="px-3 py-1.5 rounded bg-red-500/20 border border-red-500/40 text-xs hover:bg-red-500/30">
        Retry
      </button>
    )}
  </div>
);
