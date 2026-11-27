import React, { useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bot,
  Boxes,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  FlaskConical,
  Gauge,
  GitBranch,
  HelpCircle,
  LayoutDashboard,
  LogOut,
  Menu,
  Radio,
  RotateCcw,
  Settings,
  Shield,
  ShoppingCart,
  Truck,
  X,
  Zap,
} from "lucide-react";
import { useAuth } from "../contexts/AuthContext";
import { useLiveUpdates } from "../hooks/useLiveUpdates";
import { apiRequest } from "../services/api";

const PRIMARY_NAV = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/inventory", label: "Warehouse Stock", icon: Boxes },
  { to: "/orders", label: "Customer Orders", icon: ClipboardCheck },
  { to: "/procurement", label: "Buy Approvals", icon: ShoppingCart },
  { to: "/suppliers", label: "Suppliers", icon: Truck },
  { to: "/agents", label: "AI Assistant", icon: Bot },
];

const MORE_NAV = [
  { to: "/allocation", label: "Stock Reservation", icon: GitBranch },
  { to: "/simulation", label: "What-If Simulator", icon: FlaskConical },
  { to: "/alerts", label: "Alerts", icon: AlertTriangle },
  { to: "/events", label: "Live Activity Log", icon: Radio },
  { to: "/reports", label: "Reports & CSV", icon: BarChart3 },
  { to: "/evaluation", label: "Accuracy Checks", icon: Gauge },
  { to: "/admin", label: "Users & Audit", icon: Shield },
  { to: "/settings", label: "Settings", icon: Settings },
];

const ROUTE_TITLES: Record<string, string> = {
  "/": "Overview",
  "/inventory": "Warehouse Stock",
  "/orders": "Customer Orders",
  "/allocation": "Stock Reservation",
  "/suppliers": "Suppliers",
  "/agents": "AI Assistant",
  "/procurement": "Buy Approvals",
  "/simulation": "What-If Simulator",
  "/events": "Live Activity Log",
  "/alerts": "Alerts",
  "/reports": "Reports & CSV",
  "/evaluation": "Accuracy Checks",
  "/admin": "Users & Audit",
  "/settings": "Settings",
};

export const DashboardLayout: React.FC = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const { connected } = useLiveUpdates();

  const isMoreRoute = MORE_NAV.some((item) => item.to === location.pathname);
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(isMoreRoute);
  const [demoOpen, setDemoOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [demoFeedback, setDemoFeedback] = useState<string | null>(null);

  const { data: alerts } = useQuery({
    queryKey: ["alerts-count"],
    queryFn: () => apiRequest<any[]>("/alerts"),
    refetchInterval: 15000,
  });
  const openAlertCount = (alerts || []).filter((a) => a.resolution_status === "OPEN").length;

  const demoMutation = useMutation({
    mutationFn: (payload: { action: string }) =>
      apiRequest("/demo/trigger", { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: (_data, vars) => {
      setDemoFeedback(`${vars.action.replace(/_/g, " ")} done.`);
      queryClient.invalidateQueries();
      setTimeout(() => setDemoFeedback(null), 4000);
    },
    onError: (err: Error) => {
      setDemoFeedback(`Error: ${err.message}`);
      setTimeout(() => setDemoFeedback(null), 4000);
    },
  });

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  const currentSection = ROUTE_TITLES[location.pathname] || "Page";

  return (
    <div className="min-h-screen flex bg-[#070B14] text-slate-100">
      {mobileOpen && (
        <div
          className="fixed inset-0 bg-black/60 z-40 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Minimal, Airy Sidebar */}
      <aside
        className={`fixed lg:sticky top-0 left-0 z-50 h-screen bg-[#0A101E] border-r border-[#1B253B] flex flex-col transition-all duration-200 ${
          collapsed ? "w-[70px]" : "w-60"
        } ${mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"}`}
      >
        <div className="h-14 px-4 flex items-center justify-between border-b border-[#1B253B]">
          <NavLink to="/" className="flex items-center gap-2.5 overflow-hidden">
            <div className="h-8 w-8 rounded-lg bg-gradient-to-br from-blue-500 to-cyan-400 flex items-center justify-center shrink-0">
              <Zap className="h-4 w-4 text-slate-950 stroke-[2.5]" />
            </div>
            {!collapsed && (
              <span className="text-sm font-bold tracking-wider text-white truncate">
                STOCKPILOT
              </span>
            )}
          </NavLink>
          <button
            onClick={() => setCollapsed(!collapsed)}
            className="hidden lg:flex p-1 rounded hover:bg-slate-800 text-slate-400"
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
          <button
            onClick={() => setMobileOpen(false)}
            className="lg:hidden p-1 rounded hover:bg-slate-800 text-slate-400"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto py-4 px-3 space-y-1">
          {PRIMARY_NAV.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3 py-2.5 rounded-lg text-[13px] font-medium transition-colors ${
                    isActive
                      ? "bg-blue-500/15 text-blue-300 border border-blue-500/30"
                      : "text-slate-300 hover:text-white hover:bg-slate-800/50 border border-transparent"
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </NavLink>
            );
          })}

          <div className="pt-4 mt-4 border-t border-[#1B253B]">
            {!collapsed ? (
              <button
                onClick={() => setMoreOpen(!moreOpen)}
                className="w-full flex items-center justify-between px-3 py-2 text-xs font-medium text-slate-400 hover:text-slate-200 rounded-lg"
              >
                <span>More Tools</span>
                <div className="flex items-center gap-1.5">
                  {openAlertCount > 0 && (
                    <span className="px-1.5 py-0.5 text-[10px] font-mono rounded-full bg-red-500/20 text-red-400">
                      {openAlertCount}
                    </span>
                  )}
                  <ChevronDown className={`h-3.5 w-3.5 transition-transform ${moreOpen ? "rotate-180" : ""}`} />
                </div>
              </button>
            ) : null}

            {(moreOpen || collapsed) && (
              <div className="mt-1 space-y-0.5">
                {MORE_NAV.map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      onClick={() => setMobileOpen(false)}
                      title={collapsed ? item.label : undefined}
                      className={({ isActive }) =>
                        `flex items-center justify-between px-3 py-2 rounded-lg text-xs font-medium transition-colors ${
                          isActive
                            ? "bg-blue-500/15 text-blue-300 border border-blue-500/30"
                            : "text-slate-400 hover:text-white hover:bg-slate-800/50 border border-transparent"
                        }`
                      }
                    >
                      <div className="flex items-center gap-3 truncate">
                        <Icon className="h-3.5 w-3.5 shrink-0" />
                        {!collapsed && <span className="truncate">{item.label}</span>}
                      </div>
                      {!collapsed && item.to === "/alerts" && openAlertCount > 0 && (
                        <span className="px-1.5 py-0.5 text-[10px] font-mono rounded-full bg-red-500/20 text-red-400">
                          {openAlertCount}
                        </span>
                      )}
                    </NavLink>
                  );
                })}
              </div>
            )}
          </div>
        </nav>

        <div className="p-3 border-t border-[#1B253B] text-xs">
          {!collapsed ? (
            <div className="flex items-center justify-between gap-2">
              <div className="truncate">
                <div className="font-medium text-slate-200 truncate">{user?.full_name}</div>
                <div className="text-[11px] text-slate-400 truncate capitalize">
                  {user?.role.replace(/_/g, " ").toLowerCase()}
                </div>
              </div>
              <button
                onClick={handleLogout}
                className="p-1.5 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-red-400 transition"
                title="Sign out"
              >
                <LogOut className="h-4 w-4" />
              </button>
            </div>
          ) : (
            <button
              onClick={handleLogout}
              className="w-full flex justify-center p-1.5 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-red-400 transition"
              title="Sign out"
            >
              <LogOut className="h-4 w-4" />
            </button>
          )}
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 bg-[#0A101E]/90 backdrop-blur border-b border-[#1B253B] px-5 md:px-8 flex items-center justify-between gap-3 sticky top-0 z-30">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-1.5 rounded-lg hover:bg-slate-800 text-slate-300"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="text-sm font-medium text-white truncate">{currentSection}</span>
            <span className="hidden sm:inline-flex items-center gap-1.5 text-[11px] text-emerald-400">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
              {connected ? "Live" : "Connected"}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => {
                setDemoOpen(!demoOpen);
                if (helpOpen) setHelpOpen(false);
              }}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition ${
                demoOpen
                  ? "bg-cyan-500/20 border-cyan-400/50 text-cyan-300"
                  : "bg-[#111A2E] border-[#263554] text-slate-200 hover:border-cyan-500/40"
              }`}
            >
              <Activity className="h-3.5 w-3.5 text-cyan-400" />
              <span>Demo Events</span>
            </button>

            <button
              onClick={() => {
                setHelpOpen(!helpOpen);
                if (demoOpen) setDemoOpen(false);
              }}
              className="p-2 rounded-lg bg-[#111A2E] border border-[#263554] text-slate-300 hover:text-white transition"
              title="How this works"
            >
              <HelpCircle className="h-4 w-4" />
            </button>
          </div>
        </header>

        {helpOpen && (
          <div className="bg-[#0C1426] border-b border-blue-500/30 px-5 md:px-8 py-4 no-print">
            <div className="max-w-5xl mx-auto flex flex-col sm:flex-row sm:items-center justify-between gap-4 text-xs text-slate-300">
              <div className="space-y-1">
                <div className="font-semibold text-white">How STOCKPILOT AI Works</div>
                <p className="text-slate-400">
                  1. Checks real warehouse stock &nbsp;→&nbsp; 2. Flags customer orders that will miss their due date &nbsp;→&nbsp; 3. Suggests restock purchases for human approval.
                </p>
              </div>
              <button onClick={() => setHelpOpen(false)} className="text-slate-400 hover:text-white self-start sm:self-center">
                Dismiss
              </button>
            </div>
          </div>
        )}

        {demoOpen && (
          <div className="bg-[#0C1426] border-b border-cyan-500/30 px-5 md:px-8 py-3.5 no-print">
            <div className="max-w-5xl mx-auto flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-2">
                {[
                  { label: "Demand Spike (-95kg Steel)", action: "DEMAND_SPIKE" },
                  { label: "Receive Stock (+120kg)", action: "RECEIVE_STOCK" },
                  { label: "Delay Shipment (+4d)", action: "DELAY_SHIPMENT" },
                  { label: "New Urgent Order", action: "CREATE_ORDER" },
                  { label: "Trigger Feed Failure", action: "TRIGGER_FEED_FAILURE" },
                  { label: "Restore Feed", action: "RESTORE_FEED" },
                  { label: "Replay DLQ Event", action: "REPLAY_FAILED_EVENT" },
                  { label: "Reset", action: "RESET_DEMO" },
                ].map((btn) => (
                  <button
                    key={btn.action}
                    disabled={demoMutation.isPending}
                    onClick={() => demoMutation.mutate({ action: btn.action })}
                    className="px-2.5 py-1.5 rounded-md text-[11px] font-medium bg-[#141E36] hover:bg-[#1B2947] border border-[#28385C] text-slate-200 disabled:opacity-50 inline-flex items-center gap-1 transition"
                  >
                    {btn.action === "RESET_DEMO" && <RotateCcw className="h-3 w-3" />}
                    {btn.label}
                  </button>
                ))}
              </div>
              {demoFeedback && <span className="text-xs font-mono text-emerald-400">{demoFeedback}</span>}
            </div>
          </div>
        )}

        <main className="flex-1 px-5 py-6 md:px-8 max-w-6xl w-full mx-auto overflow-x-hidden">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
