import React, { useEffect, useState } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bell,
  Bot,
  Boxes,
  ChevronLeft,
  ChevronRight,
  ChevronDown,
  Check,
  ClipboardList,
  Factory,
  FileCheck2,
  GitCompareArrows,
  HelpCircle,
  Home,
  LayoutDashboard,
  Lightbulb,
  LogOut,
  Menu,
  MessageSquareWarning,
  Moon,
  Search,
  Settings,
  ShieldAlert,
  Sun,
  TrendingUp,
  User as UserIcon,
  Users,
  X,
} from "lucide-react";
import clsx from "clsx";
import { apiFetch } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { ClarityLogo } from "../ui/Logo";
import { OnboardingModal } from "../ui/OnboardingModal";
import { StatusBadge } from "../ui/DesignSystem";

interface NavItem {
  label: string;
  path: string;
  icon: React.ElementType;
}

const NAV_SECTIONS: Array<{ title: string; items: NavItem[] }> = [
  {
    title: "MAIN MENU",
    items: [
      { label: "Home", path: "/", icon: Home },
      { label: "Inventory", path: "/inventory", icon: Boxes },
      { label: "Customer Orders", path: "/orders", icon: ClipboardList },
      { label: "Delivery Problems", path: "/delivery-risk", icon: AlertTriangle },
      { label: "Purchase Orders", path: "/purchase-orders", icon: FileCheck2 },
      { label: "Suppliers", path: "/suppliers", icon: Factory },
    ],
  },
  {
    title: "SMART TOOLS",
    items: [
      { label: "Ambiguity Resolution", path: "/ambiguity", icon: MessageSquareWarning },
      { label: "Agent Workspace", path: "/agent-workspace", icon: Bot },
      { label: "Predictive Intelligence", path: "/predictive", icon: TrendingUp },
      { label: "Allocation Optimizer", path: "/allocation-planner", icon: GitCompareArrows },
      { label: "Agent Recommendations", path: "/recommendations", icon: Lightbulb },
    ],
  },
  {
    title: "MANAGEMENT",
    items: [
      { label: "Reports", path: "/analytics", icon: BarChart3 },
      { label: "Activity History", path: "/events", icon: Activity },
      { label: "Settings", path: "/settings", icon: Settings },
    ],
  },
];

const ROUTE_TITLES: Array<{ prefix: string; title: string }> = [
  { prefix: "/inventory/", title: "Material Details" },
  { prefix: "/inventory", title: "Inventory" },
  { prefix: "/orders/", title: "Order Details" },
  { prefix: "/orders", title: "Customer Orders" },
  { prefix: "/delivery-risk", title: "Delivery Problems" },
  { prefix: "/predictive", title: "Predictive & Decision Intelligence" },
  { prefix: "/agent-workspace", title: "ClarityStock Agent Workspace" },
  { prefix: "/allocation-planner", title: "Allocation Optimizer" },
  { prefix: "/recommendations", title: "Solve Delivery Problems" },
  { prefix: "/ambiguity", title: "What-if Simulator & Ambiguity" },
  { prefix: "/ai-copilot", title: "AI Assistant" },
  { prefix: "/purchase-orders/", title: "Purchase Order Details" },
  { prefix: "/purchase-orders", title: "Purchase Orders" },
  { prefix: "/suppliers", title: "Suppliers" },
  { prefix: "/alerts", title: "Alerts & Notifications" },
  { prefix: "/events", title: "Activity History" },
  { prefix: "/analytics", title: "Reports" },
  { prefix: "/users", title: "User Management" },
  { prefix: "/settings", title: "Settings" },
  { prefix: "/profile", title: "User Profile" },
  { prefix: "/", title: "Home Dashboard" },
];

const OPERATOR_ACCOUNTS = [
  { role: "Inventory Planner", name: "Elena Rostova", email: "planner@claritystock.ai", pass: "Planner123!" },
  { role: "Procurement Manager", name: "Marcus Vance", email: "procurement@claritystock.ai", pass: "Procure123!" },
  { role: "Operations Manager", name: "Priya Nair", email: "operations@claritystock.ai", pass: "Ops123!" },
  { role: "System Administrator", name: "David Chen", email: "admin@claritystock.ai", pass: "Admin123!" },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, login, logout, refreshUser } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [dark, setDark] = useState(() => localStorage.getItem("claritystock_theme") === "dark");
  const [searchQuery, setSearchQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [roleSwitchOpen, setRoleSwitchOpen] = useState(false);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("claritystock_theme", dark ? "dark" : "light");
  }, [dark]);

  useEffect(() => {
    if (user && !user.onboarding_completed && !sessionStorage.getItem("claritystock_onboarding_seen")) {
      setHelpOpen(true);
      sessionStorage.setItem("claritystock_onboarding_seen", "1");
    }
  }, [user]);

  // Real-time SSE listener to invalidate queries when events or proposals update
  useEffect(() => {
    const sse = new EventSource("/api/realtime/stream");
    sse.onmessage = (ev) => {
      try {
        const parsed = JSON.parse(ev.data);
        if (parsed.topic && parsed.topic !== "heartbeat" && parsed.topic !== "connected") {
          void queryClient.invalidateQueries();
        }
      } catch {
        // ignore parse errors
      }
    };
    return () => sse.close();
  }, [queryClient]);

  const { data: alerts } = useQuery({
    queryKey: ["alerts-top"],
    queryFn: () => apiFetch<any[]>("/api/alerts"),
    refetchInterval: 30000,
  });

  const { data: searchResults } = useQuery({
    queryKey: ["global-search", searchQuery],
    queryFn: () => apiFetch<any>(`/api/search?q=${encodeURIComponent(searchQuery)}`),
    enabled: searchQuery.trim().length >= 2,
  });

  const unreadAlerts = (alerts || []).filter((a) => !a.is_read);
  const pageTitle = ROUTE_TITLES.find((r) => location.pathname === r.prefix || (r.prefix !== "/" && location.pathname.startsWith(r.prefix)))?.title || "ClarityStock AI";

  const completeOnboarding = async () => {
    try {
      await apiFetch("/api/auth/me", {
        method: "PATCH",
        body: JSON.stringify({ onboarding_completed: true }),
      });
      await refreshUser();
    } catch {
      // ignore
    }
  };

  const renderNavContent = (isMobile = false) => (
    <div className="flex h-full flex-col">
      <div className="flex h-16 items-center justify-between border-b border-slate-200 dark:border-slate-800 px-4">
        <NavLink to="/" onClick={() => setMobileOpen(false)} className="overflow-hidden">
          <ClarityLogo size={30} showWordmark={!collapsed || isMobile} />
        </NavLink>
        {!isMobile && (
          <button
            onClick={() => setCollapsed((v) => !v)}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-700 dark:hover:text-slate-200"
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        )}
        {isMobile && (
          <button onClick={() => setMobileOpen(false)} className="rounded-lg p-1.5 text-slate-500">
            <X className="h-5 w-5" />
          </button>
        )}
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
        {NAV_SECTIONS.map((sec) => (
          <div key={sec.title}>
            {(!collapsed || isMobile) && (
              <div className="px-2.5 mb-1.5 text-[10px] font-semibold tracking-wider text-slate-400 dark:text-slate-500 uppercase">
                {sec.title}
              </div>
            )}
            <div className="space-y-0.5">
              {sec.items.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.path}
                    to={item.path}
                    end={item.path === "/"}
                    onClick={() => setMobileOpen(false)}
                    title={collapsed && !isMobile ? item.label : undefined}
                    className={({ isActive }) =>
                      clsx(
                        "group flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-medium transition-all duration-150",
                        isActive
                          ? "bg-[#172554] text-white shadow-sm nav-active-indicator"
                          : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-white hover:translate-x-0.5",
                        collapsed && !isMobile && "justify-center px-2"
                      )
                    }
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    {(!collapsed || isMobile) && <span className="truncate">{item.label}</span>}
                  </NavLink>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="border-t border-slate-200 dark:border-slate-800 p-3 space-y-1">
        <NavLink
          to="/profile"
          onClick={() => setMobileOpen(false)}
          title={collapsed && !isMobile ? "User Profile" : undefined}
          className={({ isActive }) =>
            clsx(
              "flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-medium transition-colors",
              isActive
                ? "bg-[#172554] text-white"
                : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800",
              collapsed && !isMobile && "justify-center px-2"
            )
          }
        >
          <UserIcon className="h-4 w-4 shrink-0" />
          {(!collapsed || isMobile) && <span className="truncate">{user?.full_name || "Profile"}</span>}
        </NavLink>
        <button
          onClick={logout}
          title={collapsed && !isMobile ? "Sign Out" : undefined}
          className={clsx(
            "flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-medium text-slate-600 dark:text-slate-300 hover:bg-red-50 hover:text-[#DC2626] dark:hover:bg-red-950/40",
            collapsed && !isMobile && "justify-center px-2"
          )}
        >
          <LogOut className="h-4 w-4 shrink-0" />
          {(!collapsed || isMobile) && <span>Sign Out</span>}
        </button>
      </div>
    </div>
  );

  const flatSearchHits = [
    ...(searchResults?.materials || []),
    ...(searchResults?.orders || []),
    ...(searchResults?.purchase_orders || []),
    ...(searchResults?.suppliers || []),
  ];

  return (
    <div className="min-h-screen flex bg-[var(--cs-bg)] text-[var(--cs-text)]">
      {/* Desktop Sidebar */}
      <aside
        className={clsx(
          "no-print hidden lg:flex flex-col border-r border-slate-200/60 dark:border-slate-800 bg-white dark:bg-[var(--cs-sidebar-bg)] shrink-0",
          collapsed ? "w-16" : "w-64"
        )}
        style={{ transition: "width 220ms cubic-bezier(0.4,0,0.2,1)" }}
      >
        {renderNavContent(false)}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-slate-900/50" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 w-72 bg-white dark:bg-slate-900 h-full border-r border-slate-200 dark:border-slate-800">
            {renderNavContent(true)}
          </aside>
        </div>
      )}

      {/* Main Content Column */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="no-print sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-slate-200/70 dark:border-slate-800 bg-[var(--cs-header-bg)] backdrop-blur-md backdrop-saturate-150 px-4 sm:px-6 shadow-sm">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden rounded-lg p-2 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100 truncate">{pageTitle}</h2>
          </div>

          {/* Global Search */}
          <div className="relative hidden md:block w-80">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={searchQuery}
              onFocus={() => setSearchOpen(true)}
              onBlur={() => setTimeout(() => setSearchOpen(false), 180)}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                setSearchOpen(true);
              }}
              placeholder="Search materials, orders, POs..."
              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 pl-9 pr-3 py-1.5 text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:border-[#2563EB] focus:bg-white dark:focus:bg-slate-900 focus:outline-none"
            />
            {searchOpen && searchQuery.trim().length >= 2 && (
              <div className="absolute left-0 right-0 top-full mt-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-xl py-1.5 z-50 max-h-72 overflow-y-auto">
                {flatSearchHits.length === 0 ? (
                  <div className="px-3 py-2 text-xs text-slate-500">No matching records found.</div>
                ) : (
                  flatSearchHits.map((hit: any) => (
                    <button
                      key={`${hit.path}-${hit.code}`}
                      onMouseDown={() => {
                        navigate(hit.path);
                        setSearchQuery("");
                        setSearchOpen(false);
                      }}
                      className="flex w-full items-center justify-between px-3 py-2 text-left text-xs hover:bg-slate-50 dark:hover:bg-slate-800"
                    >
                      <span className="font-medium text-slate-800 dark:text-slate-100">{hit.label}</span>
                      <span className="text-[11px] text-[#2563EB]">{hit.code}</span>
                    </button>
                  ))
                )}
              </div>
            )}
          </div>

          {/* Right Controls */}
          <div className="flex items-center gap-2">
            <button
              onClick={() => setDark((d) => !d)}
              className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-800 dark:hover:text-slate-200"
              title="Toggle light/dark theme"
            >
              {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            <button
              onClick={() => setHelpOpen(true)}
              className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-800 dark:hover:text-slate-200"
              title="Platform guide & key definitions"
            >
              <HelpCircle className="h-4 w-4" />
            </button>

            <div className="relative">
              <button
                onClick={() => setNotifOpen((v) => !v)}
                className="relative rounded-lg p-2 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-800 dark:hover:text-slate-200"
                title="Notifications"
              >
                <Bell className="h-4 w-4" />
                {unreadAlerts.length > 0 && (
                  <span className="absolute right-1 top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-[#DC2626] px-1 text-[10px] font-semibold text-white">
                    {unreadAlerts.length > 9 ? "9+" : unreadAlerts.length}
                  </span>
                )}
              </button>
              {notifOpen && (
                <div className="absolute right-0 top-full mt-2 w-80 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-xl z-50">
                  <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 px-4 py-2.5">
                    <span className="text-xs font-semibold">Recent Alerts</span>
                    <button
                      onClick={() => {
                        setNotifOpen(false);
                        navigate("/alerts");
                      }}
                      className="text-xs text-[#2563EB] hover:underline"
                    >
                      View all
                    </button>
                  </div>
                  <div className="max-h-72 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800">
                    {(alerts || []).slice(0, 5).map((a) => (
                      <div key={a.id} className="px-4 py-2.5 text-xs">
                        <div className="flex items-center justify-between gap-2 mb-0.5">
                          <StatusBadge status={a.severity} />
                          <span className="text-[11px] text-slate-400">{a.alert_code}</span>
                        </div>
                        <div className="font-medium text-slate-800 dark:text-slate-200">{a.title}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {user && (
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setRoleSwitchOpen((v) => !v)}
                  className="hidden sm:flex items-center gap-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-1.5 text-xs hover:bg-slate-100 dark:hover:bg-slate-700 transition-colors shadow-xs"
                  title="Click to switch operator account"
                >
                  <span className="font-semibold text-slate-800 dark:text-slate-100">{user.full_name}</span>
                  <span className="rounded bg-[#172554] px-1.5 py-0.5 text-[10px] font-medium text-white">
                    {user.role_display}
                  </span>
                  <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
                </button>

                {roleSwitchOpen && (
                  <div className="absolute right-0 top-full mt-2 w-72 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-xl z-50 p-2">
                    <div className="px-3 py-1.5 border-b border-slate-100 dark:border-slate-800 text-[10px] font-bold text-slate-400 uppercase tracking-wider">
                      Switch Role (1-Click)
                    </div>
                    <div className="py-1 space-y-1">
                      {OPERATOR_ACCOUNTS.map((acc) => {
                        const isCurrent = user.email === acc.email;
                        return (
                          <button
                            key={acc.email}
                            type="button"
                            onClick={async () => {
                              setRoleSwitchOpen(false);
                              if (!isCurrent) {
                                await login(acc.email, acc.pass);
                                void queryClient.invalidateQueries();
                              }
                            }}
                            className={`w-full text-left px-2.5 py-2 rounded-lg text-xs flex items-center justify-between transition-colors ${
                              isCurrent
                                ? "bg-blue-50 dark:bg-blue-950/40 text-blue-700 dark:text-blue-300 font-semibold"
                                : "hover:bg-slate-50 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-300"
                            }`}
                          >
                            <div>
                              <div className="font-medium">{acc.name}</div>
                              <div className="text-[10px] text-slate-400">{acc.role}</div>
                            </div>
                            {isCurrent && <Check className="h-3.5 w-3.5 text-blue-600 shrink-0" />}
                          </button>
                        );
                      })}
                    </div>
                    <div className="border-t border-slate-100 dark:border-slate-800 pt-2 mt-1 flex items-center justify-between px-2 text-xs">
                      <NavLink
                        to="/profile"
                        onClick={() => setRoleSwitchOpen(false)}
                        className="text-slate-600 dark:text-slate-400 hover:text-blue-600 text-[11px]"
                      >
                        Profile & Settings
                      </NavLink>
                      <button
                        type="button"
                        onClick={() => {
                          setRoleSwitchOpen(false);
                          logout();
                        }}
                        className="text-red-600 hover:underline text-[11px]"
                      >
                        Sign Out
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 max-w-[1440px] w-full mx-auto">
          <div key={location.pathname} className="page-enter">
            {children}
          </div>
        </main>
      </div>

      <OnboardingModal open={helpOpen} onClose={() => setHelpOpen(false)} onComplete={completeOnboarding} />
    </div>
  );
}
