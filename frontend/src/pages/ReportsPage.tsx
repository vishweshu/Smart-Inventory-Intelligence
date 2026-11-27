import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, Printer } from "lucide-react";
import { ErrorState, LoadingState, PageHeader, StatusBadge } from "../components/ui";
import { apiRequest, formatINR, getToken } from "../services/api";

const REPORT_TABS = [
  { key: "inventory_valuation", label: "Inventory Valuation & Risk" },
  { key: "order_backlog_crd", label: "Order Backlog & CRD" },
  { key: "supplier_performance", label: "Supplier Performance" },
  { key: "procurement_recommendations", label: "Procurement Recs" },
  { key: "approval_history", label: "Approval History" },
];

export const ReportsPage: React.FC = () => {
  const [tab, setTab] = useState("inventory_valuation");

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["reports"],
    queryFn: () => apiRequest<Record<string, any[]>>("/dashboard/reports"),
  });

  const downloadCsv = async () => {
    const token = getToken();
    const res = await fetch(`/api/dashboard/reports/${tab}/csv`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `stockpilot_${tab}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (isLoading) return <LoadingState label="Compiling operational reports..." />;
  if (error) return <ErrorState message={(error as Error).message} onRetry={() => refetch()} />;

  const rows = (data && data[tab]) || [];
  const cols = rows.length > 0 ? Object.keys(rows[0]) : [];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Analytics & Executive Reports"
        subtitle="Exportable operational datasets in CSV or print-ready format"
        actions={
          <>
            <button
              onClick={downloadCsv}
              className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-xs font-medium text-white flex items-center gap-1.5 no-print"
            >
              <Download className="h-3.5 w-3.5" /> Export CSV
            </button>
            <button
              onClick={() => window.print()}
              className="px-3 py-1.5 rounded-lg bg-[#111A2E] border border-[#263554] text-xs font-medium text-slate-200 flex items-center gap-1.5 no-print"
            >
              <Printer className="h-3.5 w-3.5" /> Print Report
            </button>
          </>
        }
      />

      <div className="flex flex-wrap gap-1.5 no-print">
        {REPORT_TABS.map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${
              tab === t.key
                ? "bg-blue-600/20 border-blue-500 text-blue-300"
                : "bg-[#0D1322] border-[#1B253B] text-slate-400"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="panel overflow-hidden">
        {rows.length === 0 ? (
          <div className="p-8 text-center text-xs text-slate-400">No records for this report yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-[#1B253B] bg-[#0A101E] text-[11px] uppercase tracking-wider text-slate-400">
                  {cols.map((c) => (
                    <th key={c} className="py-2.5 px-3">{c.replace(/_/g, " ")}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1B253B]/70">
                {rows.map((row, i) => (
                  <tr key={i} className="hover:bg-[#121A2E]">
                    {cols.map((c) => {
                      const val = row[c];
                      if (c.endsWith("_inr")) {
                        return <td key={c} className="py-2 px-3 font-mono">{formatINR(val)}</td>;
                      }
                      if (["stock_status", "risk_level", "allocation_status", "status", "decision"].includes(c)) {
                        return <td key={c} className="py-2 px-3"><StatusBadge status={String(val)} /></td>;
                      }
                      return <td key={c} className="py-2 px-3 font-mono text-slate-300">{String(val ?? "-")}</td>;
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
