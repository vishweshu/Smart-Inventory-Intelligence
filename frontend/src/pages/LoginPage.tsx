import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, Boxes, CheckCircle2, Clock, ShieldCheck, Zap } from "lucide-react";
import { useAuth } from "../contexts/AuthContext";

const DEMO_ACCOUNTS = [
  { username: "procurement", title: "Procurement Manager", desc: "Approve restock orders & compare suppliers" },
  { username: "operations", title: "Operations Manager", desc: "Track late customer orders & delivery dates" },
  { username: "planner", title: "Inventory Planner", desc: "Manage warehouse stock & reservations" },
  { username: "admin", title: "Administrator", desc: "Full system access, logs & event replay" },
];

export const LoginPage: React.FC = () => {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState("procurement");
  const [password, setPassword] = useState("StockPilot@2026");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(username, password);
      navigate("/");
    } catch (err: any) {
      setError(err.message || "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#070B14] flex items-center justify-center p-4 md:p-8">
      <div className="w-full max-w-5xl grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        {/* Left: Plain-English Product Explanation */}
        <div className="panel p-7 lg:col-span-7 flex flex-col justify-between space-y-6">
          <div className="space-y-5">
            <div className="flex items-center gap-3">
              <div className="h-11 w-11 rounded-xl bg-gradient-to-br from-blue-500 to-cyan-400 flex items-center justify-center shrink-0">
                <Zap className="h-6 w-6 text-slate-950 stroke-[2.5]" />
              </div>
              <div>
                <h1 className="text-xl font-bold tracking-wide text-white">STOCKPILOT AI</h1>
                <p className="text-xs text-cyan-400">
                  Smart Factory Inventory &amp; On-Time Delivery Assistant
                </p>
              </div>
            </div>

            <div className="space-y-2">
              <h2 className="text-lg font-semibold text-white">
                Prevent late customer deliveries before raw materials run out.
              </h2>
              <p className="text-sm text-slate-300 leading-relaxed">
                Factories often miss delivery deadlines because raw materials get double-booked,
                suppliers deliver late, or stock runs out unexpectedly. STOCKPILOT AI watches your
                warehouse in real time and tells you exactly what to do next.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="p-3.5 rounded-xl bg-[#090F1E] border border-[#1B253B] space-y-1.5">
                <Boxes className="h-4 w-4 text-cyan-400" />
                <div className="text-xs font-semibold text-white">1. True Stock</div>
                <p className="text-[11px] text-slate-400 leading-relaxed">
                  Knows what is free to use vs. already reserved for existing orders.
                </p>
              </div>
              <div className="p-3.5 rounded-xl bg-[#090F1E] border border-[#1B253B] space-y-1.5">
                <Clock className="h-4 w-4 text-amber-400" />
                <div className="text-xs font-semibold text-white">2. Early Warnings</div>
                <p className="text-[11px] text-slate-400 leading-relaxed">
                  Flags orders that will be late and explains the exact missing material.
                </p>
              </div>
              <div className="p-3.5 rounded-xl bg-[#090F1E] border border-[#1B253B] space-y-1.5">
                <ShieldCheck className="h-4 w-4 text-emerald-400" />
                <div className="text-xs font-semibold text-white">3. Human Control</div>
                <p className="text-[11px] text-slate-400 leading-relaxed">
                  AI suggests what to buy, but only a human manager can approve orders.
                </p>
              </div>
            </div>
          </div>

          <div className="pt-4 border-t border-[#1B253B] space-y-2.5">
            <div className="text-xs font-medium text-slate-300">
              Pick a demo role below to pre-fill login (password: <code className="text-cyan-300 font-mono">StockPilot@2026</code>):
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {DEMO_ACCOUNTS.map((acc) => {
                const active = username === acc.username;
                return (
                  <button
                    key={acc.username}
                    type="button"
                    onClick={() => {
                      setUsername(acc.username);
                      setPassword("StockPilot@2026");
                    }}
                    className={`text-left p-3 rounded-xl border transition flex items-start justify-between gap-2 ${
                      active
                        ? "bg-blue-500/15 border-blue-500/50 text-white"
                        : "bg-[#090F1E] border-[#1B253B] text-slate-300 hover:border-slate-600"
                    }`}
                  >
                    <div>
                      <div className="text-xs font-semibold">{acc.title}</div>
                      <div className="text-[11px] text-slate-400 mt-0.5">{acc.desc}</div>
                    </div>
                    {active && <CheckCircle2 className="h-4 w-4 text-blue-400 shrink-0 mt-0.5" />}
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Right: Clean Sign-In Card */}
        <div className="panel p-7 lg:col-span-5 flex flex-col justify-center">
          <div className="mb-6">
            <h2 className="text-lg font-semibold text-white">Sign in to Workspace</h2>
            <p className="text-xs text-slate-400 mt-1">
              Selected demo user: <span className="font-mono text-cyan-400">{username}</span>
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">Username</label>
              <input
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
                className="w-full px-3.5 py-2.5 rounded-lg bg-[#080D1A] border border-[#1E2B45] text-sm text-white focus:outline-none focus:border-blue-500"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">Password</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                className="w-full px-3.5 py-2.5 rounded-lg bg-[#080D1A] border border-[#1E2B45] text-sm text-white focus:outline-none focus:border-blue-500"
              />
            </div>

            {error && (
              <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-xs text-red-400">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-2.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-sm font-semibold text-white transition disabled:opacity-50 inline-flex items-center justify-center gap-2"
            >
              <span>{submitting ? "Signing in..." : "Open Dashboard"}</span>
              <ArrowRight className="h-4 w-4" />
            </button>
          </form>
        </div>
      </div>
    </div>
  );
};
