"use client";

import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import type { EvalRow, EvalRun } from "@/lib/types";

const COLORS = ["#0f766e", "#2563eb", "#d97706", "#7c3aed", "#db2777", "#64748b", "#059669", "#dc2626"];
const asPct = (v: number) => `${Math.round(v * 100)}%`;

/** Accuracy against cost: the best choice sits top-left. Bubble size is average latency. */
export function AccuracyCostChart({ runs }: { runs: EvalRun[] }) {
  return (
    <ResponsiveContainer width="100%" height={300}>
      <ScatterChart margin={{ top: 10, right: 20, bottom: 20, left: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
        <XAxis
          type="number"
          dataKey="cost_per_1k_docs_usd"
          name="Cost per 1,000 documents"
          tickFormatter={(v: number) => `$${v}`}
          label={{
            value: "cost per 1,000 documents (USD, list price)",
            position: "insideBottom",
            offset: -10,
            fontSize: 12,
          }}
          fontSize={12}
        />
        <YAxis
          type="number"
          dataKey="field_accuracy"
          name="Field accuracy"
          domain={[0.5, 1]}
          tickFormatter={asPct}
          fontSize={12}
        />
        <ZAxis type="number" dataKey="avg_latency_ms" range={[60, 400]} name="Avg latency (ms)" />
        <Tooltip
          cursor={{ strokeDasharray: "3 3" }}
          formatter={(value, name) =>
            name === "Field accuracy" ? asPct(Number(value)) : name === "Cost per 1,000 documents" ? `$${value}` : value
          }
        />
        <Legend verticalAlign="top" height={36} wrapperStyle={{ fontSize: 12 }} />
        {runs.map((run, i) => (
          <Scatter
            key={run.id}
            name={`${run.model} · ${run.prompt_variant}`}
            data={[run]}
            fill={COLORS[i % COLORS.length]}
          />
        ))}
      </ScatterChart>
    </ResponsiveContainer>
  );
}

/** What would a different review threshold do? Computed from the per-document results of one run. */
export function thresholdCurve(rows: EvalRow[]) {
  const scored = rows.filter((r) => r.status !== "caution");
  const points = [];
  for (let t = 0.5; t <= 0.995; t += 0.01) {
    const auto = scored.filter((r) => !r.has_issues && r.confidence >= t);
    points.push({
      threshold: Number(t.toFixed(2)),
      stp: auto.length / scored.length,
      escaped: auto.filter((r) => r.status === "fail").length / scored.length,
    });
  }
  return points;
}

export function ThresholdChart({ rows, threshold }: { rows: EvalRow[]; threshold: number }) {
  return (
    <ResponsiveContainer width="100%" height={260}>
      <LineChart data={thresholdCurve(rows)} margin={{ top: 10, right: 20, bottom: 20, left: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
        <XAxis
          dataKey="threshold"
          type="number"
          domain={[0.5, 0.99]}
          tickFormatter={asPct}
          fontSize={12}
          label={{ value: "review threshold", position: "insideBottom", offset: -10, fontSize: 12 }}
        />
        <YAxis domain={[0, 1]} tickFormatter={asPct} fontSize={12} />
        <Tooltip formatter={(v) => asPct(Number(v))} labelFormatter={(v) => `threshold ${asPct(Number(v))}`} />
        <Legend verticalAlign="top" height={30} wrapperStyle={{ fontSize: 12 }} />
        <ReferenceLine x={threshold} stroke="#0f172a" strokeDasharray="4 4" />
        <Line
          type="stepAfter"
          dataKey="stp"
          name="Straight-through rate"
          stroke="#0f766e"
          dot={false}
          strokeWidth={2}
        />
        <Line type="stepAfter" dataKey="escaped" name="Escaped errors" stroke="#dc2626" dot={false} strokeWidth={2} />
      </LineChart>
    </ResponsiveContainer>
  );
}
