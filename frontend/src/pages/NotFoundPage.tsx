import React from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ArrowLeft, Compass, Home, LayoutDashboard, Boxes, ClipboardCheck, Bot } from "lucide-react";

export const NotFoundPage: React.FC = () => {
  const location = useLocation();
  const navigate = useNavigate();

  return (
    <div className="min-h-[75vh] flex items-center justify-center p-6">
      <div className="panel max-w-lg w-full p-8 text-center space-y-6">
        <div className="mx-auto h-14 w-14 rounded-2xl bg-blue-500/10 border border-blue-500/30 flex items-center justify-center">
          <Compass className="h-7 w-7 text-cyan-400" />
        </div>

        <div className="space-y-2">
          <div className="inline-flex items-center px-2.5 py-0.5 rounded-full bg-slate-800/80 border border-slate-700 text-[11px] font-mono text-cyan-400">
            ERROR 404 • ROUTE NOT FOUND
          </div>
          <h1 className="text-2xl font-bold text-white tracking-tight">
            We couldn&apos;t find that workspace view
          </h1>
          <p className="text-sm text-slate-400 leading-relaxed">
            The path{" "}
            <code className="px-1.5 py-0.5 rounded bg-[#070B14] border border-[#1B253B] font-mono text-xs text-slate-200">
              {location.pathname}
            </code>{" "}
            doesn&apos;t exist or may have been moved.
          </p>
        </div>

        <div className="flex flex-wrap items-center justify-center gap-3">
          <button
            onClick={() => navigate(-1)}
            className="px-4 py-2 rounded-lg bg-[#111A2E] hover:bg-[#17233D] border border-[#263554] text-xs font-medium text-slate-200 inline-flex items-center gap-1.5 transition"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Go Back
          </button>
          <Link
            to="/"
            className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-xs font-semibold text-white inline-flex items-center gap-1.5 transition"
          >
            <Home className="h-3.5 w-3.5" /> Return to Command Center
          </Link>
        </div>

        <div className="pt-5 border-t border-[#1B253B]">
          <div className="text-[11px] font-medium text-slate-500 uppercase tracking-wider mb-3">
            Quick Destinations
          </div>
          <div className="grid grid-cols-2 gap-2 text-left">
            {[
              { to: "/", label: "Command Center", icon: LayoutDashboard },
              { to: "/inventory", label: "Inventory Engine", icon: Boxes },
              { to: "/orders", label: "Order Control Tower", icon: ClipboardCheck },
              { to: "/agents", label: "AI Agent Copilot", icon: Bot },
            ].map((dest) => {
              const Icon = dest.icon;
              return (
                <Link
                  key={dest.to}
                  to={dest.to}
                  className="p-2.5 rounded-lg bg-[#090E1B] hover:bg-[#111A2E] border border-[#1B253B] text-xs text-slate-300 flex items-center gap-2 transition"
                >
                  <Icon className="h-3.5 w-3.5 text-cyan-400 shrink-0" />
                  <span>{dest.label}</span>
                </Link>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
};
