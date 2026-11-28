import React, { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  Filter,
  HelpCircle,
  Package,
  ShieldAlert,
  Sparkles,
  Truck,
} from "lucide-react";
import { apiFetch } from "../lib/api";
import { Button, Card, LoadingState, PageHeader } from "../components/ui/DesignSystem";

export function DeliveryRiskPage() {
  const [filter, setFilter] = useState("ALL");

  const { data: risks, isLoading } = useQuery({
    queryKey: ["delivery-risk"],
    queryFn: () => apiFetch<any[]>("/api/delivery-risk"),
  });

  if (isLoading) return <LoadingState label="Checking order delivery schedules..." />;

  const active = (risks || []).filter((r) => !["Cancelled", "Shipped"].includes(r.status));
  const filtered = active.filter((r) => {
    if (filter === "ALL") return true;
    if (filter === "LATE") return r.risk_level === "CRITICAL" || r.days_early_or_late < 0;
    if (filter === "WATCH") return r.risk_level === "HIGH RISK" || r.risk_level === "MEDIUM RISK";
    if (filter === "ON_TIME") return r.risk_level === "ON TRACK" || r.risk_level === "LOW RISK";
    return r.risk_level === filter;
  });

  const lateCount = active.filter((r) => r.risk_level === "CRITICAL" || r.days_early_or_late < 0).length;
  const watchCount = active.filter((r) => r.risk_level === "HIGH RISK" || r.risk_level === "MEDIUM RISK").length;
  const onTimeCount = active.filter((r) => r.risk_level === "ON TRACK" || r.risk_level === "LOW RISK").length;

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-12">
      {/* Top Header */}
      <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-6 shadow-sm">
        <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300 border border-rose-200/60">
                <AlertTriangle className="h-3.5 w-3.5" />
                Delivery Monitor
              </span>
            </div>
            <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
              Delivery Problems
            </h1>
            <p className="text-sm text-slate-600 dark:text-slate-300 mt-1">
              See which customer orders are at risk of arriving late and what actions will keep them on time.
            </p>
          </div>

          <Link to="/recommendations">
            <Button className="bg-blue-600 hover:bg-blue-700 text-white shadow-sm">
              <Sparkles className="h-4 w-4 mr-1.5" />
              Solve Delivery Problems
            </Button>
          </Link>
        </div>

        {/* 3 Quick Status Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mt-6 pt-5 border-t border-slate-100 dark:border-slate-800">
          <div
            onClick={() => setFilter("LATE")}
            className={`p-3.5 rounded-xl border cursor-pointer transition-all ${
              filter === "LATE"
                ? "border-rose-500 bg-rose-50/80 dark:bg-rose-950/40 ring-2 ring-rose-500/20"
                : "border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-800/40 hover:border-rose-300"
            }`}
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-rose-700 dark:text-rose-300 flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-rose-600" />
                Urgent Action Needed (Late)
              </span>
              <span className="text-xl font-bold text-rose-700 dark:text-rose-300">{lateCount}</span>
            </div>
            <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
              Orders that will miss their customer delivery deadline unless expedited.
            </p>
          </div>

          <div
            onClick={() => setFilter("WATCH")}
            className={`p-3.5 rounded-xl border cursor-pointer transition-all ${
              filter === "WATCH"
                ? "border-amber-500 bg-amber-50/80 dark:bg-amber-950/40 ring-2 ring-amber-500/20"
                : "border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-800/40 hover:border-amber-300"
            }`}
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-amber-700 dark:text-amber-300 flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-amber-500" />
                Watch Closely (At Risk)
              </span>
              <span className="text-xl font-bold text-amber-700 dark:text-amber-300">{watchCount}</span>
            </div>
            <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
              Material buffer is thin. Any supplier delay will impact shipping.
            </p>
          </div>

          <div
            onClick={() => setFilter("ON_TIME")}
            className={`p-3.5 rounded-xl border cursor-pointer transition-all ${
              filter === "ON_TIME"
                ? "border-emerald-500 bg-emerald-50/80 dark:bg-emerald-950/40 ring-2 ring-emerald-500/20"
                : "border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-800/40 hover:border-emerald-300"
            }`}
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-emerald-700 dark:text-emerald-300 flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-emerald-600" />
                On Schedule (Safe)
              </span>
              <span className="text-xl font-bold text-emerald-700 dark:text-emerald-300">{onTimeCount}</span>
            </div>
            <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
              All materials ready or arriving well ahead of delivery date.
            </p>
          </div>
        </div>
      </div>

      {/* Main Order Problem Cards */}
      <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-6 shadow-sm">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-5">
          <div className="flex items-center gap-2">
            <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
              Customer Order Delivery Status ({filtered.length})
            </h2>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-xs text-slate-500">Filter:</span>
            <button
              onClick={() => setFilter("ALL")}
              className={`px-3 py-1 text-xs rounded-lg font-medium border ${
                filter === "ALL"
                  ? "bg-slate-900 text-white dark:bg-white dark:text-slate-900 border-transparent"
                  : "bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700"
              }`}
            >
              Show All ({active.length})
            </button>
            <button
              onClick={() => setFilter("LATE")}
              className={`px-3 py-1 text-xs rounded-lg font-medium border ${
                filter === "LATE"
                  ? "bg-rose-600 text-white border-rose-600"
                  : "bg-white dark:bg-slate-800 text-rose-600 dark:text-rose-400 border-slate-200 dark:border-slate-700"
              }`}
            >
              Late Only ({lateCount})
            </button>
          </div>
        </div>

        <div className="space-y-4">
          {filtered.map((r) => {
            const isLate = r.days_early_or_late < 0;
            const isCritical = r.risk_level === "CRITICAL";
            const isWatch = r.risk_level === "HIGH RISK" || r.risk_level === "MEDIUM RISK";

            return (
              <div
                key={r.order_code}
                className={`rounded-xl border p-5 transition-all ${
                  isLate || isCritical
                    ? "border-rose-200 bg-rose-50/40 dark:bg-rose-950/20 dark:border-rose-900/50"
                    : isWatch
                    ? "border-amber-200 bg-amber-50/40 dark:bg-amber-950/20 dark:border-amber-900/50"
                    : "border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900"
                }`}
              >
                {/* Header row */}
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pb-3 border-b border-slate-200/60 dark:border-slate-800">
                  <div className="flex items-center gap-3">
                    <div
                      className={`h-9 w-9 rounded-lg flex items-center justify-center shrink-0 ${
                        isLate || isCritical
                          ? "bg-rose-100 text-rose-700 dark:bg-rose-900/60 dark:text-rose-300"
                          : isWatch
                          ? "bg-amber-100 text-amber-700 dark:bg-amber-900/60 dark:text-amber-300"
                          : "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/60 dark:text-emerald-300"
                      }`}
                    >
                      {isLate || isCritical ? <AlertCircle className="h-5 w-5" /> : isWatch ? <AlertTriangle className="h-5 w-5" /> : <CheckCircle2 className="h-5 w-5" />}
                    </div>

                    <div>
                      <div className="flex items-center gap-2">
                        <Link
                          to={`/orders/${r.order_code}`}
                          className="text-base font-bold text-blue-600 dark:text-blue-400 hover:underline"
                        >
                          {r.order_code}
                        </Link>
                        <span className="text-sm font-semibold text-slate-800 dark:text-slate-100">
                          — {r.customer_name}
                        </span>
                      </div>
                      <span className="text-xs text-slate-500">Customer Sales Order</span>
                    </div>
                  </div>

                  <div className="flex items-center gap-3">
                    <span
                      className={`text-xs font-bold px-3 py-1 rounded-full ${
                        isLate || isCritical
                          ? "bg-rose-100 text-rose-800 dark:bg-rose-900/80 dark:text-rose-200"
                          : isWatch
                          ? "bg-amber-100 text-amber-800 dark:bg-amber-900/80 dark:text-amber-200"
                          : "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/80 dark:text-emerald-200"
                      }`}
                    >
                      {isLate
                        ? `Expected to be ${Math.abs(r.days_early_or_late)} days late`
                        : isCritical
                        ? "Critical risk (Bottleneck detected)"
                        : isWatch
                        ? "Delivery at risk"
                        : r.days_early_or_late > 0
                        ? `On schedule (${r.days_early_or_late}d ahead)`
                        : "On schedule (On time)"}
                    </span>
                  </div>
                </div>

                {/* Body details: Dates and Root Causes */}
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-4 text-xs">
                  {/* Column 1: Dates in Plain English */}
                  <div className="bg-white dark:bg-slate-800/80 rounded-xl p-3.5 border border-slate-200 dark:border-slate-700/60 space-y-2">
                    <span className="font-semibold text-slate-700 dark:text-slate-200 block uppercase tracking-wider text-[10px]">
                      Delivery Timeline
                    </span>
                    <div className="flex justify-between items-center">
                      <span className="text-slate-500">Customer Promised Date:</span>
                      <strong className="text-slate-900 dark:text-slate-100">{r.crd_date}</strong>
                    </div>
                    <div className="flex justify-between items-center">
                      <span className="text-slate-500">Estimated Ready Date:</span>
                      <strong className={isLate ? "text-rose-600 dark:text-rose-400" : "text-slate-900 dark:text-slate-100"}>
                        {r.projected_ship_date}
                      </strong>
                    </div>
                    <div className="flex justify-between items-center pt-1 border-t border-slate-100 dark:border-slate-700">
                      <span className="text-slate-500">Time Buffer:</span>
                      <span className={`font-bold ${isLate ? "text-rose-600" : "text-emerald-600"}`}>
                        {r.days_early_or_late >= 0 ? `+${r.days_early_or_late} days ahead` : `${r.days_early_or_late} days behind`}
                      </span>
                    </div>
                  </div>

                  {/* Column 2: What is the cause? */}
                  <div className="bg-white dark:bg-slate-800/80 rounded-xl p-3.5 border border-slate-200 dark:border-slate-700/60 space-y-1.5 md:col-span-1">
                    <span className="font-semibold text-slate-700 dark:text-slate-200 block uppercase tracking-wider text-[10px]">
                      Why is this happening?
                    </span>
                    <ul className="space-y-1 text-slate-600 dark:text-slate-300">
                      {(r.main_risk_factors || []).map((f: string, idx: number) => (
                        <li key={idx} className="flex items-start gap-1.5">
                          <span className="mt-1 h-1.5 w-1.5 rounded-full bg-slate-400 shrink-0" />
                          <span>{f}</span>
                        </li>
                      ))}
                    </ul>
                  </div>

                  {/* Column 3: Recommended Action */}
                  <div className="bg-white dark:bg-slate-800/80 rounded-xl p-3.5 border border-slate-200 dark:border-slate-700/60 flex flex-col justify-between">
                    <div>
                      <span className="font-semibold text-slate-700 dark:text-slate-200 block uppercase tracking-wider text-[10px]">
                        What should I do?
                      </span>
                      <p className="text-slate-700 dark:text-slate-300 mt-1 leading-relaxed">
                        {r.recommended_mitigation || "Generate an expedited purchase order for missing raw materials."}
                      </p>
                    </div>

                    <div className="mt-3 pt-2 flex items-center justify-between border-t border-slate-100 dark:border-slate-700">
                      <Link
                        to="/recommendations"
                        className="text-xs font-semibold text-blue-600 dark:text-blue-400 hover:text-blue-700 flex items-center gap-1"
                      >
                        Solve problem now <ArrowRight className="h-3.5 w-3.5" />
                      </Link>
                      <Link
                        to={`/orders/${r.order_code}`}
                        className="text-xs text-slate-500 hover:text-slate-700 dark:hover:text-slate-300"
                      >
                        View order details
                      </Link>
                    </div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
