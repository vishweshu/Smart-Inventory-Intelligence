import React from "react";

export function ClarityLogo({ size = 32, showWordmark = false, light = false }: { size?: number; showWordmark?: boolean; light?: boolean }) {
  return (
    <div className="inline-flex items-center gap-2.5 select-none">
      <svg
        width={size}
        height={size}
        viewBox="0 0 64 64"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-label="StockPilot AI logo"
        className="shrink-0"
      >
        <rect width="64" height="64" rx="14" fill="#172554" />
        <path
          d="M16 25L32 16L48 25V41L32 50L16 41V25Z"
          stroke="#60A5FA"
          strokeWidth="2.5"
          strokeLinejoin="round"
          fill="#1E3A8A"
        />
        <path d="M16 25L32 34L48 25" stroke="#93C5FD" strokeWidth="2.2" strokeLinejoin="round" />
        <path d="M32 34V50" stroke="#93C5FD" strokeWidth="2.2" />
        <path d="M41 13C46.5 14.5 50.5 18.5 52 24" stroke="#38BDF8" strokeWidth="2.4" strokeLinecap="round" />
        <circle cx="52" cy="12" r="2.5" fill="#38BDF8" />
        <circle cx="46" cy="45" r="10" fill="#16A34A" stroke="#172554" strokeWidth="2" />
        <path d="M41.5 45L44.5 48L50.5 42" stroke="#FFFFFF" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      {showWordmark && (
        <div className="leading-tight">
          <div className={`font-semibold tracking-tight text-base ${light ? "text-white" : "text-[#0F172A] dark:text-slate-100"}`}>
            StockPilot <span className="text-[#2563EB] dark:text-blue-400">AI</span>
          </div>
          <div className={`text-[11px] ${light ? "text-slate-300" : "text-[#64748B] dark:text-slate-400"}`}>
            Intelligent Inventory &amp; Supply Chain Intelligence
          </div>
        </div>
      )}
    </div>
  );
}
