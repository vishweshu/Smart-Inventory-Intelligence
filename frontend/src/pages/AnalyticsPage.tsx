import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Download, Printer } from "lucide-react";
import { apiFetch, getStoredToken } from "../lib/api";
import { Button, Card, LoadingState, PageHeader, StatusBadge } from "../components/ui/DesignSystem";

const PIE_COLORS = ["#16A34A", "#2563EB", "#D97706", "#DC2626", "#172554"];

export function AnalyticsPage() {
  const { data, isLoading } = useQuery({
    queryKey: ["analytics-full"],
    queryFn: () => apiFetch<any>("/api/analytics"),
  });

  if (isLoading || !data) return <LoadingState label="Generating operational & ambiguity analytics..." />;

  const downloadCsv = async (report: string) => {
    const token = getStoredToken();
    const res = await fetch(`/api/analytics/export?report=${report}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    const text = await res.text();
    const blob = new Blob([text], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `claritystock-${report}-report.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const amb = data.ambiguity_analytics;
  const bm = amb.benchmark_evaluation;

  return (
    <div>
      <PageHeader
        title="Reports & Analytics"
        description="Inventory health, allocation efficiency, delivery risk distribution, and ambiguity detection benchmark metrics."
        actions={
          <div className="flex flex-wrap gap-2 no-print">
            <Button size="sm" variant="outline" onClick={() => void downloadCsv("inventory")}>
              <Download className="h-3.5 w-3.5" /> Inventory CSV
            </Button>
            <Button size="sm" variant="outline" onClick={() => void downloadCsv("orders")}>
              <Download className="h-3.5 w-3.5" /> Orders CSV
            </Button>
            <Button size="sm" variant="outline" onClick={() => void downloadCsv("ambiguity")}>
              <Download className="h-3.5 w-3.5" /> Ambiguity CSV
            </Button>
            <Button size="sm" variant="primary" onClick={() => window.print()}>
              <Printer className="h-3.5 w-3.5" /> Print Report
            </Button>
          </div>
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-6">
        <Card title="Inventory Volume by Category" subtitle="On-hand vs allocated vs net available">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.inventory_by_category}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="category" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="on_hand" name="On-Hand" fill="#172554" radius={[4, 4, 0, 0]} />
                <Bar dataKey="allocated" name="Allocated" fill="#2563EB" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card title="Customer Order Risk Distribution" subtitle={`Allocation fill rate: ${data.allocation_efficiency.fill_rate_pct}%`}>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={data.order_risk_distribution} dataKey="count" nameKey="risk_level" cx="50%" cy="50%" outerRadius={85} label>
                  {data.order_risk_distribution.map((_: any, i: number) => (
                    <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Ambiguity Evaluation & Benchmark */}
      <Card
        className="mb-6"
        title="Ambiguity Detection & Resolution Evaluation"
        subtitle={bm.dataset_note}
      >
        <div className="grid grid-cols-2 sm:grid-cols-6 gap-3 mb-4 text-xs">
          <div className="rounded-lg bg-slate-50 dark:bg-slate-800 p-3">
            <div className="text-slate-500">Live Analyzed</div>
            <div className="text-lg font-semibold mt-0.5">{amb.live_summary.total_inputs_analyzed}</div>
          </div>
          <div className="rounded-lg bg-slate-50 dark:bg-slate-800 p-3">
            <div className="text-slate-500">Clarification Rate</div>
            <div className="text-lg font-semibold mt-0.5">{amb.live_summary.clarification_completion_rate_pct}%</div>
          </div>
          <div className="rounded-lg bg-emerald-50 dark:bg-emerald-950/40 p-3">
            <div className="text-slate-500">Benchmark Precision</div>
            <div className="text-lg font-semibold text-[#16A34A] mt-0.5">{(bm.metrics.precision * 100).toFixed(1)}%</div>
          </div>
          <div className="rounded-lg bg-emerald-50 dark:bg-emerald-950/40 p-3">
            <div className="text-slate-500">Benchmark Recall</div>
            <div className="text-lg font-semibold text-[#16A34A] mt-0.5">{(bm.metrics.recall * 100).toFixed(1)}%</div>
          </div>
          <div className="rounded-lg bg-blue-50 dark:bg-blue-950/40 p-3">
            <div className="text-slate-500">Benchmark F1</div>
            <div className="text-lg font-semibold text-[#2563EB] mt-0.5">{(bm.metrics.f1 * 100).toFixed(1)}%</div>
          </div>
          <div className="rounded-lg bg-slate-50 dark:bg-slate-800 p-3">
            <div className="text-slate-500">Category Accuracy</div>
            <div className="text-lg font-semibold mt-0.5">{(bm.metrics.category_accuracy * 100).toFixed(1)}%</div>
          </div>
        </div>

        <div className="overflow-x-auto max-h-96 overflow-y-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                <th className="py-2 pr-3">ID</th>
                <th className="py-2 pr-3">Benchmark Input</th>
                <th className="py-2 pr-3">Expected</th>
                <th className="py-2 pr-3">Predicted</th>
                <th className="py-2 pr-3">Uncertainty</th>
                <th className="py-2">Outcome</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {bm.cases.map((c: any) => (
                <tr key={c.id}>
                  <td className="py-2 pr-3 font-mono">{c.id}</td>
                  <td className="py-2 pr-3">{c.text}</td>
                  <td className="py-2 pr-3"><StatusBadge status={c.expected_category} /></td>
                  <td className="py-2 pr-3"><StatusBadge status={c.predicted_category} /></td>
                  <td className="py-2 pr-3">{c.uncertainty_score}/100</td>
                  <td className="py-2 font-semibold">{c.outcome}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
