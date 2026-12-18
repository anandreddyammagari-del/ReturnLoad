import React from "react";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Legend,
} from "recharts";

export type ChartRow = {
  name: string;
  benefit: number;
  co2_kg?: number;
  utilization?: number;
};

export function StrategyChart({
  title,
  rows,
}: {
  title: string;
  rows: ChartRow[];
}) {
  if (!rows.length) return null;
  return (
    <div className="chart-card">
      <p className="eyebrow">VISUAL COMPARISON</p>
      <h4>{title}</h4>
      <div style={{ width: "100%", height: 220 }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e9ed" />
            <XAxis dataKey="name" tick={{ fontSize: 12, fill: "#15243a" }} />
            <YAxis tick={{ fontSize: 11, fill: "#526777" }} />
            <Tooltip />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <Bar
              dataKey="benefit"
              name="Incremental benefit (₹)"
              fill="#0a704f"
              radius={[4, 4, 0, 0]}
            />
            {rows[0].co2_kg !== undefined && (
              <Bar
                dataKey="co2_kg"
                name="Estimated CO₂ (kg)"
                fill="#173b54"
                radius={[4, 4, 0, 0]}
              />
            )}
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
