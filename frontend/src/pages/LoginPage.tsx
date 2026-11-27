import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, Building2, Lock, Mail, ShieldCheck, User as UserIcon, Zap, CheckCircle2 } from "lucide-react";
import { apiFetch, setStoredToken } from "../lib/api";
import { useAuth } from "../lib/auth";
import { ClarityLogo } from "../components/ui/Logo";
import { Button } from "../components/ui/DesignSystem";

const DEMO_ACCOUNTS = [
  {
    role: "Inventory Planner",
    name: "Elena Rostova",
    email: "planner@claritystock.ai",
    password: "Planner123!",
    badgeColor: "bg-blue-100 text-blue-800 dark:bg-blue-900/60 dark:text-blue-300",
    description: "Analyzes stock, runs allocations & requests PO proposals",
  },
  {
    role: "Procurement Manager",
    name: "Marcus Vance",
    email: "procurement@claritystock.ai",
    password: "Procure123!",
    badgeColor: "bg-purple-100 text-purple-800 dark:bg-purple-900/60 dark:text-purple-300",
    description: "Reviews suppliers, authorizes & approves PO proposals",
  },
  {
    role: "Operations Manager",
    name: "Priya Nair",
    email: "operations@claritystock.ai",
    password: "Ops123!",
    badgeColor: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/60 dark:text-emerald-300",
    description: "Monitors overall fulfillment health and CRD delivery risks",
  },
  {
    role: "System Administrator",
    name: "David Chen",
    email: "admin@claritystock.ai",
    password: "Admin123!",
    badgeColor: "bg-amber-100 text-amber-800 dark:bg-amber-900/60 dark:text-amber-300",
    description: "Full control over users, policies, feeds & audit logs",
  },
];

export function LoginPage() {
  const { login, refreshUser } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [department, setDepartment] = useState("Operations");
  const [roleName, setRoleName] = useState("INVENTORY_PLANNER");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        const res = await apiFetch<{ access_token: string }>("/api/auth/register", {
          method: "POST",
          body: JSON.stringify({
            email,
            password,
            full_name: fullName,
            department,
            role_name: roleName,
          }),
        });
        setStoredToken(res.access_token);
        await refreshUser();
      }
      navigate("/");
    } catch (err: any) {
      setError(err.message || "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleQuickLogin = async (accEmail: string, accPass: string) => {
    setEmail(accEmail);
    setPassword(accPass);
    setError("");
    setSubmitting(true);
    try {
      await login(accEmail, accPass);
      navigate("/");
    } catch (err: any) {
      setError(err.message || "Quick login failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F8FAFC] dark:bg-slate-950 flex flex-col justify-center py-10 px-4 sm:px-6 lg:px-8">
      <div className="mx-auto w-full max-w-5xl grid grid-cols-1 lg:grid-cols-5 gap-6 items-stretch">
        <div className="lg:col-span-3 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-8 shadow-sm">
          <div className="mb-6">
            <ClarityLogo size={38} showWordmark />
            <p className="mt-3 text-xs font-medium text-[#2563EB]">
              Understand Clearly. Predict Early. Act Confidently.
            </p>
            <div className="mt-4 flex gap-2 border-b border-slate-100 dark:border-slate-800 pb-3">
              <button
                type="button"
                onClick={() => {
                  setMode("login");
                  setError("");
                }}
                className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold ${
                  mode === "login"
                    ? "bg-[#172554] text-white"
                    : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode("register");
                  setError("");
                }}
                className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold ${
                  mode === "register"
                    ? "bg-[#172554] text-white"
                    : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                }`}
              >
                Create Account
              </button>
            </div>
            <h1 className="mt-3 text-xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
              {mode === "login" ? "Sign in to StockPilot AI" : "Create your StockPilot workspace account"}
            </h1>
          </div>

          {error && (
            <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs font-medium text-[#DC2626]">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === "register" && (
              <>
                <div>
                  <label className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1">Full Name</label>
                  <div className="relative">
                    <UserIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                    <input
                      type="text"
                      required
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder="Jane Doe"
                      className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 pl-9 pr-3 py-2 text-sm focus:border-[#2563EB] focus:outline-none"
                    />
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1">Role</label>
                    <select
                      value={roleName}
                      onChange={(e) => setRoleName(e.target.value)}
                      className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
                    >
                      <option value="INVENTORY_PLANNER">Inventory Planner</option>
                      <option value="PROCUREMENT_MANAGER">Procurement Manager</option>
                      <option value="OPERATIONS_MANAGER">Operations Manager</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1">Department</label>
                    <div className="relative">
                      <Building2 className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                      <input
                        type="text"
                        value={department}
                        onChange={(e) => setDepartment(e.target.value)}
                        className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 pl-9 pr-3 py-2 text-sm"
                      />
                    </div>
                  </div>
                </div>
              </>
            )}

            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1">Work Email</label>
              <div className="relative">
                <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="planner@claritystock.ai"
                  className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 pl-9 pr-3 py-2 text-sm focus:border-[#2563EB] focus:outline-none"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1">Password</label>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  type="password"
                  required
                  minLength={6}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 pl-9 pr-3 py-2 text-sm focus:border-[#2563EB] focus:outline-none"
                />
              </div>
            </div>

            <Button type="submit" loading={submitting} className="w-full py-2.5">
              {mode === "login" ? "Sign In" : "Create Account & Continue"}
              <ArrowRight className="h-4 w-4" />
            </Button>
          </form>

          <div className="mt-6 flex items-center gap-2 text-xs text-slate-500">
            <ShieldCheck className="h-4 w-4 text-[#16A34A]" />
            <span>Role-based access control and security enforced server-side.</span>
          </div>
        </div>

        {/* Right Platform Capabilities & 1-Click Login Panel */}
        <div className="lg:col-span-2 rounded-2xl border border-slate-200 dark:border-slate-800 bg-[#172554] text-white p-6 flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <Zap className="h-5 w-5 text-amber-400" />
              <h2 className="text-base font-semibold">1-Click Fast Login</h2>
            </div>
            <p className="text-xs text-blue-200 mb-4 leading-relaxed">
              Click any operator profile below to instantly log in with full role permissions:
            </p>

            <div className="space-y-2.5">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  onClick={() => handleQuickLogin(acc.email, acc.password)}
                  disabled={submitting}
                  className="w-full text-left rounded-xl border border-white/10 bg-white/5 hover:bg-white/15 p-3 transition-colors flex items-center justify-between group disabled:opacity-50"
                >
                  <div className="min-w-0 pr-2">
                    <div className="flex items-center gap-1.5">
                      <span className="font-semibold text-xs text-white group-hover:text-blue-300 transition-colors">
                        {acc.name}
                      </span>
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-blue-500/30 text-blue-200 font-medium">
                        {acc.role}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-300 truncate mt-0.5">{acc.email}</div>
                    <div className="text-[10px] text-slate-400 mt-0.5">Password: <code className="text-amber-300 font-mono">{acc.password}</code></div>
                  </div>
                  <div className="shrink-0 h-7 px-2.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-[11px] font-semibold flex items-center gap-1">
                    Login
                  </div>
                </button>
              ))}
            </div>
          </div>

          <div className="mt-5 border-t border-white/10 pt-3 text-[11px] text-blue-200 flex items-center gap-1.5">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400 shrink-0" />
            <span>Ready-to-use seeded manufacturing accounts with test data.</span>
          </div>
        </div>
      </div>
    </div>
  );
}
