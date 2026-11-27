import React from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const HEALTH_COLORS: Record<string, string> = {
  Healthy: "#10B981",
  Low: "#F59E0B",
  Critical: "#F97316",
  "Out of Stock": "#EF4444",
};

const RISK_COLORS: Record<string, string> = {
  "On-time": "#10B981",
  "At Risk": "#F59E0B",
  Delayed: "#F97316",
  Critical: "#EF4444",
};

export const InventoryHealthChart: React.FC<{ data: Array<{ name: string; value: number }> }> = ({ data }) => (
  <ResponsiveContainer width="100%" height={220}>
    <PieChart>
      <Pie data={data} dataKey="value" nameKey="name" cx="50%" cy="50%" innerRadius={52} outerRadius={80} paddingAngle={3}>
        {data.map((entry) => (
          <Cell key={entry.name} fill={HEALTH_COLORS[entry.name] || "#3B82F6"} />
        ))}
      </Pie>
      <Tooltip
        contentStyle={{ backgroundColor: "#0D1322", border: "1px solid #1B253B", borderRadius: 8, fontSize: 12 }}
      />
      <Legend wrapperStyle={{ fontSize: 11 }} />
    </PieChart>
  </ResponsiveContainer>
);

export const OrderRiskBarChart: React.FC<{ data: Array<{ name: string; value: number }> }> = ({ data }) => (
  <ResponsiveContainer width="100%" height={220}>
    <BarChart data={data} margin={{ top: 10, right: 10, left: -15, bottom: 0 }}>
      <CartesianGrid strokeDasharray="3 3" stroke="#1B253B" />
      <XAxis dataKey="name" stroke="#94A3B8" fontSize={11} />
      <YAxis stroke="#94A3B8" fontSize={11} allowDecimals={false} />
      <Tooltip
        contentStyle={{ backgroundColor: "#0D1322", border: "1px solid #1B253B", borderRadius: 8, fontSize: 12 }}
      />
      <Bar dataKey="value" radius={[4, 4, 0, 0]}>
        {data.map((entry) => (
          <Cell key={entry.name} fill={RISK_COLORS[entry.name] || "#3B82F6"} />
        ))}
      </Bar>
    </BarChart>
  </ResponsiveContainer>
);

export const ConsumptionTrendChart: React.FC<{
  data: Array<{
    date: string;
    daily_consumption: number | null;
    forecast_demand: number | null;
    projected_stock: number | null;
  }>;
}> = ({ data }) => (
  <ResponsiveContainer width="100%" height={250}>
    <AreaChart data={data} margin={{ top: 10, right: 10, left: -10, bottom: 0 }}>
      <defs>
        <linearGradient id="consGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="5%" stopColor="#3B82F6" stopOpacity={0.35} />
          <stop offset="95%" stopColor="#3B82F6" stopOpacity={0} />
        </linearGradient>
        <linearGradient id="projGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="5%" stopColor="#06B6D4" stopOpacity={0.35} />
          <stop offset="95%" stopColor="#06B6D4" stopOpacity={0} />
        </linearGradient>
      </defs>
      <CartesianGrid strokeDasharray="3 3" stroke="#1B253B" />
      <XAxis dataKey="date" stroke="#94A3B8" fontSize={10} />
      <YAxis stroke="#94A3B8" fontSize={11} />
      <Tooltip
        contentStyle={{ backgroundColor: "#0D1322", border: "1px solid #1B253B", borderRadius: 8, fontSize: 12 }}
      />
      <Legend wrapperStyle={{ fontSize: 11 }} />
      <Area
        type="monotone"
        dataKey="daily_consumption"
        name="Actual Daily Consumption"
        stroke="#3B82F6"
        fill="url(#consGrad)"
        strokeWidth={2}
        connectNulls={false}
      />
      <Area
        type="monotone"
        dataKey="forecast_demand"
        name="Forecast Daily Demand"
        stroke="#F59E0B"
        fill="none"
        strokeDasharray="4 4"
        strokeWidth={2}
      />
    </AreaChart>
  </ResponsiveContainer>
);
