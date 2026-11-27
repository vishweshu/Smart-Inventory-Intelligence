import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Award, Clock, Truck } from "lucide-react";
import { ErrorState, LoadingState, PageHeader, StatusBadge } from "../components/ui";
import { apiRequest, formatDateShort, formatINR } from "../services/api";

export const SuppliersPage: React.FC = () => {
  const [selectedMatId, setSelectedMatId] = useState<number>(1);

  const { data: suppliers, isLoading, error, refetch } = useQuery({
    queryKey: ["suppliers"],
    queryFn: () => apiRequest<any[]>("/suppliers"),
  });

  const { data: materials } = useQuery({
    queryKey: ["inventory-materials"],
    queryFn: () => apiRequest<any[]>("/inventory/materials"),
  });

  const { data: alternatives } = useQuery({
    queryKey: ["supplier-alternatives", selectedMatId],
    queryFn: () => apiRequest<any>(`/suppliers/${selectedMatId}/alternatives`),
    enabled: Boolean(selectedMatId),
  });

  if (isLoading) return <LoadingState label="Analyzing supplier reliability and lead times..." />;
  if (error) return <ErrorState message={(error as Error).message} onRetry={() => refetch()} />;

  const list = suppliers || [];
  const topReliable = [...list].sort((a, b) => b.reliability_score - a.reliability_score).slice(0, 3);
  const watchList = [...list].sort((a, b) => a.on_time_delivery_rate - b.on_time_delivery_rate).slice(0, 3);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Supplier Intelligence & Alternative Sourcing"
        subtitle="Real-time vendor reliability analytics, late shipment tracking, and deterministic alternative supplier comparison"
      />

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="panel p-4">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-emerald-400 mb-3">
            <Award className="h-4 w-4" /> Most Reliable Suppliers
          </div>
          <div className="space-y-2">
            {topReliable.map((s) => (
              <div key={s.id} className="p-2.5 rounded-lg bg-[#090E1B] border border-[#1B253B] flex justify-between items-center text-xs">
                <div>
                  <div className="font-semibold text-white">{s.name}</div>
                  <div className="text-[11px] text-slate-400">{s.city} • Avg LT: {s.avg_lead_time_days}d</div>
                </div>
                <div className="text-right font-mono">
                  <div className="text-emerald-400 font-bold">{s.reliability_score}/100</div>
                  <div className="text-[10px] text-slate-400">OTD {s.on_time_delivery_rate}%</div>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="panel p-4">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-orange-400 mb-3">
            <Clock className="h-4 w-4" /> Suppliers With Frequent Delays
          </div>
          <div className="space-y-2">
            {watchList.map((s) => (
              <div key={s.id} className="p-2.5 rounded-lg bg-[#090E1B] border border-[#1B253B] flex justify-between items-center text-xs">
                <div>
                  <div className="font-semibold text-white">{s.name}</div>
                  <div className="text-[11px] text-slate-400">
                    Delayed Shipments: {s.delayed_shipments_count} • Avg Delay: +{s.avg_delay_days}d
                  </div>
                </div>
                <div className="text-right font-mono">
                  <div className="text-red-400 font-bold">OTD {s.on_time_delivery_rate}%</div>
                  <div className="text-[10px] text-slate-400">Risk {s.risk_score}</div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Alternative Supplier Recommendation Engine */}
      <div className="panel p-4 space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-cyan-400">
              <Truck className="h-4 w-4" /> Alternative Supplier Recommendation Engine
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              Select a material to compare registered suppliers on unit cost, lead time, and reliability score.
            </p>
          </div>
          <select
            value={selectedMatId}
            onChange={(e) => setSelectedMatId(Number(e.target.value))}
            className="px-3 py-1.5 rounded bg-[#090E1B] border border-[#1B253B] text-xs text-white"
          >
            {(materials || []).map((m) => (
              <option key={m.id} value={m.id}>
                {m.material_code} — {m.name}
              </option>
            ))}
          </select>
        </div>

        {alternatives && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-[#1B253B] text-[11px] uppercase text-slate-400">
                  <th className="py-2 px-3">Supplier</th>
                  <th className="py-2 px-3 text-right">Unit Cost</th>
                  <th className="py-2 px-3 text-right">Lead Time</th>
                  <th className="py-2 px-3 text-right">MOQ</th>
                  <th className="py-2 px-3 text-right">OTD Rate</th>
                  <th className="py-2 px-3 text-right">Reliability</th>
                  <th className="py-2 px-3 text-right">Composite Score</th>
                  <th className="py-2 px-3">Role</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1B253B]/70">
                {alternatives.options.map((opt: any) => (
                  <tr key={opt.supplier_id} className={opt.supplier_id === alternatives.recommended?.supplier_id ? "bg-cyan-500/10" : ""}>
                    <td className="py-2 px-3 font-medium text-white">
                      {opt.supplier_name} <span className="text-[11px] text-slate-400">({opt.city})</span>
                    </td>
                    <td className="py-2 px-3 text-right font-mono">{formatINR(opt.unit_cost)}</td>
                    <td className="py-2 px-3 text-right font-mono">{opt.lead_time_days} days</td>
                    <td className="py-2 px-3 text-right font-mono">{opt.min_order_qty}</td>
                    <td className="py-2 px-3 text-right font-mono">{opt.on_time_delivery_rate}%</td>
                    <td className="py-2 px-3 text-right font-mono">{opt.reliability_score}</td>
                    <td className="py-2 px-3 text-right font-mono font-bold text-cyan-400">{opt.composite_score}</td>
                    <td className="py-2 px-3">
                      {opt.supplier_id === alternatives.recommended?.supplier_id ? (
                        <StatusBadge status="ACTIVE" />
                      ) : opt.is_preferred ? (
                        <span className="text-[11px] text-slate-400">Primary</span>
                      ) : (
                        <span className="text-[11px] text-slate-500">Backup</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Full Supplier Directory */}
      <div className="panel overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-[#1B253B] bg-[#0A101E] text-[11px] uppercase tracking-wider text-slate-400">
                <th className="py-2.5 px-3">Supplier</th>
                <th className="py-2.5 px-3">Supplied Materials</th>
                <th className="py-2.5 px-3 text-right">Avg LT</th>
                <th className="py-2.5 px-3 text-right">OTD %</th>
                <th className="py-2.5 px-3 text-right">Avg Delay</th>
                <th className="py-2.5 px-3 text-right">Quality</th>
                <th className="py-2.5 px-3 text-right">Risk Score</th>
                <th className="py-2.5 px-3">Late History</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1B253B]/70">
              {list.map((s) => (
                <tr key={s.id} className="hover:bg-[#121A2E]">
                  <td className="py-2.5 px-3">
                    <div className="font-semibold text-white">{s.name}</div>
                    <div className="text-[11px] font-mono text-slate-400">
                      {s.supplier_code} • {s.contact_email}
                    </div>
                  </td>
                  <td className="py-2.5 px-3 text-slate-300 max-w-xs">
                    {s.supplied_materials.map((m: any) => m.name).join(", ") || "-"}
                  </td>
                  <td className="py-2.5 px-3 text-right font-mono">{s.avg_lead_time_days}d</td>
                  <td className="py-2.5 px-3 text-right font-mono">
                    <span className={s.on_time_delivery_rate < 80 ? "text-red-400" : "text-emerald-400"}>
                      {s.on_time_delivery_rate}%
                    </span>
                  </td>
                  <td className="py-2.5 px-3 text-right font-mono">{s.avg_delay_days}d</td>
                  <td className="py-2.5 px-3 text-right font-mono">{s.quality_score}</td>
                  <td className="py-2.5 px-3 text-right font-mono">
                    <StatusBadge status={s.risk_score >= 45 ? "HIGH" : s.risk_score >= 25 ? "MEDIUM" : "HEALTHY"} />
                  </td>
                  <td className="py-2.5 px-3 text-[11px] text-slate-400">
                    {s.late_shipment_history.length > 0
                      ? s.late_shipment_history.map((h: any) => `${h.shipment_number} (+${h.delay_days}d, ETA ${formatDateShort(h.expected_arrival_date)})`).join("; ")
                      : "No late shipments"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
