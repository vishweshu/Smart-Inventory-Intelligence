import React, { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpDown, Plus, Search } from "lucide-react";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";
import {
  Button,
  Card,
  ConfirmModal,
  InfoTooltip,
  LoadingState,
  PageHeader,
  StatusBadge,
} from "../components/ui/DesignSystem";
import type { MaterialItem } from "../types";

export function InventoryPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("ALL");
  const [status, setStatus] = useState("ALL");
  const [sortBy, setSortBy] = useState<"material_code" | "net_availability" | "projected_shortage_qty">("material_code");
  const [sortAsc, setSortAsc] = useState(true);

  const [addOpen, setAddOpen] = useState(false);
  const [matCode, setMatCode] = useState("");
  const [matName, setMatName] = useState("");
  const [matCategory, setMatCategory] = useState("Metals");
  const [matUnit, setMatUnit] = useState("units");
  const [unitCost, setUnitCost] = useState("25");
  const [onHand, setOnHand] = useState("100");
  const [safetyStock, setSafetyStock] = useState("30");
  const [reorderPoint, setReorderPoint] = useState("60");
  const [leadTime, setLeadTime] = useState("5");
  const [supplierId, setSupplierId] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [feedback, setFeedback] = useState("");

  const { data, isLoading } = useQuery({
    queryKey: ["inventory", search, category, status],
    queryFn: () =>
      apiFetch<{ items: MaterialItem[]; categories: string[] }>(
        `/api/inventory?search=${encodeURIComponent(search)}&category=${encodeURIComponent(category)}&status=${encodeURIComponent(status)}`
      ),
  });

  const { data: suppliers } = useQuery({
    queryKey: ["suppliers-dropdown"],
    queryFn: () => apiFetch<any[]>("/api/suppliers"),
  });

  const canAdd = ["INVENTORY_PLANNER", "PROCUREMENT_MANAGER", "ADMIN"].includes(user?.role_name || "");

  const createMatMut = useMutation({
    mutationFn: () =>
      apiFetch<any>("/api/inventory", {
        method: "POST",
        body: JSON.stringify({
          material_code: matCode,
          name: matName,
          category: matCategory,
          unit: matUnit,
          unit_cost: Number(unitCost),
          on_hand_qty: Number(onHand),
          safety_stock: Number(safetyStock),
          reorder_point: Number(reorderPoint),
          lead_time_days: Number(leadTime),
          supplier_id: Number(supplierId || suppliers?.[0]?.id),
        }),
      }),
    onSuccess: (res) => {
      setAddOpen(false);
      setErrorMsg("");
      setMatCode("");
      setMatName("");
      setFeedback(`Added material ${res.material_code} (${res.name}).`);
      void qc.invalidateQueries();
    },
    onError: (err: any) => setErrorMsg(err.message || "Failed to add material."),
  });

  const sortedItems = useMemo(() => {
    const list = [...(data?.items || [])];
    list.sort((a, b) => {
      const av = a[sortBy];
      const bv = b[sortBy];
      if (typeof av === "number" && typeof bv === "number") return sortAsc ? av - bv : bv - av;
      return sortAsc ? String(av).localeCompare(String(bv)) : String(bv).localeCompare(String(av));
    });
    return list;
  }, [data?.items, sortBy, sortAsc]);

  const toggleSort = (col: typeof sortBy) => {
    if (sortBy === col) setSortAsc((v) => !v);
    else {
      setSortBy(col);
      setSortAsc(true);
    }
  };

  if (isLoading) return <LoadingState label="Loading inventory balances..." />;

  return (
    <div>
      <PageHeader
        title="Inventory Management"
        description="Real-time raw material balances calculated on the backend. Unconfirmed POs are excluded from Net Availability."
        actions={
          canAdd && (
            <Button
              size="sm"
              onClick={() => {
                setSupplierId(String(suppliers?.[0]?.id || ""));
                setAddOpen(true);
              }}
            >
              <Plus className="h-4 w-4" /> Add Material
            </Button>
          )
        }
      />

      {feedback && (
        <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-[#16A34A]">
          {feedback}
        </div>
      )}

      <div className="mb-4 rounded-xl border border-blue-200 dark:border-blue-900 bg-blue-50/70 dark:bg-blue-950/30 px-4 py-3 text-xs text-slate-700 dark:text-slate-200 flex flex-wrap items-center justify-between gap-2">
        <div>
          <strong>Core Inventory Formula:</strong>{" "}
          <code className="rounded bg-white dark:bg-slate-800 px-1.5 py-0.5 font-semibold text-[#172554] dark:text-blue-300">
            Net Availability = On-hand + Confirmed Incoming − Allocated
          </code>
        </div>
        <span className="text-slate-500 dark:text-slate-400">Click any material row to inspect movements, related orders, and receive stock.</span>
      </div>

      <Card>
        <div className="flex flex-wrap items-center gap-3 mb-4">
          <div className="relative flex-1 min-w-[220px]">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search material ID or name (e.g. RM-102)..."
              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 pl-9 pr-3 py-2 text-sm focus:border-[#2563EB] focus:outline-none"
            />
          </div>
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
          >
            <option value="ALL">All Categories</option>
            {(data?.categories || []).map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
          >
            <option value="ALL">All Statuses</option>
            <option value="Healthy">Healthy</option>
            <option value="Low Stock">Low Stock</option>
            <option value="Critical">Critical</option>
            <option value="Out of Stock">Out of Stock</option>
          </select>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800 text-xs font-semibold text-slate-500 dark:text-slate-400">
                <th className="py-3 pr-4">
                  <button onClick={() => toggleSort("material_code")} className="inline-flex items-center gap-1 hover:text-slate-900">
                    Material <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="py-3 pr-4">Category</th>
                <th className="py-3 pr-4 text-right">On-hand</th>
                <th className="py-3 pr-4 text-right">
                  Confirmed Incoming
                  <InfoTooltip term="Confirmed Incoming" explanation="Only confirmed/in-transit POs are included. Draft/unconfirmed POs are shown separately and excluded from Net Availability." />
                </th>
                <th className="py-3 pr-4 text-right">Allocated</th>
                <th className="py-3 pr-4 text-right">
                  <button onClick={() => toggleSort("net_availability")} className="inline-flex items-center gap-1 hover:text-slate-900">
                    Net Avail. <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="py-3 pr-4 text-right">
                  <button onClick={() => toggleSort("projected_shortage_qty")} className="inline-flex items-center gap-1 hover:text-slate-900">
                    Shortage <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="py-3 pr-4">Safety / Reorder</th>
                <th className="py-3 pr-4">Supplier (Lead)</th>
                <th className="py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {sortedItems.map((m) => (
                <tr key={m.id} className="hover:bg-slate-50/80 dark:hover:bg-slate-800/40 transition-colors">
                  <td className="py-3 pr-4">
                    <Link to={`/inventory/${m.material_code}`} className="font-semibold text-[#2563EB] hover:underline">
                      {m.material_code}
                    </Link>
                    <div className="text-xs text-slate-600 dark:text-slate-300">{m.name}</div>
                  </td>
                  <td className="py-3 pr-4 text-xs text-slate-600 dark:text-slate-400">{m.category}</td>
                  <td className="py-3 pr-4 text-right tabular-nums">{m.on_hand_qty} {m.unit}</td>
                  <td className="py-3 pr-4 text-right tabular-nums">
                    <span className="text-[#2563EB] font-medium">{m.confirmed_incoming_qty}</span>
                    {m.unconfirmed_po_qty > 0 && (
                      <div className="text-[10px] text-slate-400">+{m.unconfirmed_po_qty} unconfirmed</div>
                    )}
                  </td>
                  <td className="py-3 pr-4 text-right tabular-nums">{m.allocated_qty}</td>
                  <td className="py-3 pr-4 text-right font-semibold tabular-nums">{m.net_availability} {m.unit}</td>
                  <td className="py-3 pr-4 text-right tabular-nums">
                    {m.projected_shortage_qty > 0 ? (
                      <span className="font-semibold text-[#DC2626]">{m.projected_shortage_qty} {m.unit}</span>
                    ) : (
                      <span className="text-slate-400">0</span>
                    )}
                  </td>
                  <td className="py-3 pr-4 text-xs text-slate-500 tabular-nums">{m.safety_stock} / {m.reorder_point}</td>
                  <td className="py-3 pr-4 text-xs text-slate-600 dark:text-slate-300">
                    {m.supplier_name} <span className="text-slate-400">({m.lead_time_days}d)</span>
                  </td>
                  <td className="py-3"><StatusBadge status={m.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <ConfirmModal
        open={addOpen}
        title="Add Raw Material"
        description="Register a new material with opening stock, safety thresholds, and primary supplier."
        confirmLabel="Add Material"
        loading={createMatMut.isPending}
        onConfirm={() => createMatMut.mutate()}
        onClose={() => setAddOpen(false)}
      >
        <div className="space-y-3 text-xs">
          {errorMsg && <div className="text-[#DC2626] font-medium">{errorMsg}</div>}
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="block font-medium mb-1">Material Code</label>
              <input value={matCode} onChange={(e) => setMatCode(e.target.value)} placeholder="RM-701" className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block font-medium mb-1">Category</label>
              <input value={matCategory} onChange={(e) => setMatCategory(e.target.value)} className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            </div>
          </div>
          <div>
            <label className="block font-medium mb-1">Material Name</label>
            <input value={matName} onChange={(e) => setMatName(e.target.value)} placeholder="Stainless Steel Rod 12mm" className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="block font-medium mb-1">Unit</label>
              <input value={matUnit} onChange={(e) => setMatUnit(e.target.value)} className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1.5 text-sm" />
            </div>
            <div>
              <label className="block font-medium mb-1">Unit Cost (₹ INR)</label>
              <input type="number" value={unitCost} onChange={(e) => setUnitCost(e.target.value)} className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1.5 text-sm" />
            </div>
            <div>
              <label className="block font-medium mb-1">On-Hand Qty</label>
              <input type="number" value={onHand} onChange={(e) => setOnHand(e.target.value)} className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1.5 text-sm" />
            </div>
          </div>
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="block font-medium mb-1">Safety Stock</label>
              <input type="number" value={safetyStock} onChange={(e) => setSafetyStock(e.target.value)} className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1.5 text-sm" />
            </div>
            <div>
              <label className="block font-medium mb-1">Reorder Point</label>
              <input type="number" value={reorderPoint} onChange={(e) => setReorderPoint(e.target.value)} className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1.5 text-sm" />
            </div>
            <div>
              <label className="block font-medium mb-1">Lead Time (d)</label>
              <input type="number" value={leadTime} onChange={(e) => setLeadTime(e.target.value)} className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1.5 text-sm" />
            </div>
          </div>
          <div>
            <label className="block font-medium mb-1">Primary Supplier</label>
            <select value={supplierId} onChange={(e) => setSupplierId(e.target.value)} className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              {(suppliers || []).map((s: any) => (
                <option key={s.id} value={s.id}>{s.supplier_code} — {s.name}</option>
              ))}
            </select>
          </div>
        </div>
      </ConfirmModal>
    </div>
  );
}
