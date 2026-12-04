"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import AppShell from "@/components/AppShell";
import { ThresholdChart, thresholdCurve } from "@/components/EvalCharts";
import { Badge, Card, ErrorBox, Loading, PageHeader, Stat } from "@/components/ui";
import { PROMPT_LABEL, dateTime, fieldValue, ms, pct, usd } from "@/lib/format";
import { useEvalRun } from "@/lib/hooks";
import type { EvalRow } from "@/lib/types";

const ROW_TONE = { pass: "green", fail: "red", caution: "amber" } as const;

function RowStatus({ row }: { row: EvalRow }) {
  return <Badge tone={ROW_TONE[row.status]}>{row.status === "caution" ? "not evaluated" : row.status}</Badge>;
}

export default function EvalRunPage() {
  const id = Number(useParams<{ id: string }>().id);
  const { data: run, isLoading, error } = useEvalRun(id);
  const [threshold, setThreshold] = useState<number | null>(null);

  if (isLoading)
    return (
      <AppShell>
        <Loading />
      </AppShell>
    );
  if (!run)
    return (
      <AppShell>
        <ErrorBox error={error} />
      </AppShell>
    );

  const chosen = threshold ?? run.review_threshold;
  const atChosen = thresholdCurve(run.rows).find((p) => Math.abs(p.threshold - chosen) < 0.005);
  const fields = Object.entries(run.per_field).sort((a, b) => a[1] - b[1]);

  return (
    <AppShell>
      <PageHeader
        title={`Eval run #${run.id}: ${run.model}`}
        subtitle={`${PROMPT_LABEL[run.prompt_variant] ?? run.prompt_variant} · template v${run.template_version} · ${run.documents} test documents${run.skipped ? `, ${run.skipped} without a recorded response` : ""} · ${dateTime(run.created_at)}`}
      />
      <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-6">
        <Stat label="Field accuracy" value={pct(run.field_accuracy, 1)} />
        <Stat label="All fields right" value={pct(run.document_accuracy)} hint="documents" />
        <Stat label="Straight-through" value={pct(run.stp_rate)} hint={`at threshold ${pct(run.review_threshold)}`} />
        <Stat label="Escaped errors" value={pct(run.escaped_error_rate)} hint="wrong but not reviewed" />
        <Stat label="Latency" value={ms(run.avg_latency_ms)} hint={`p95 ${ms(run.p95_latency_ms)}`} />
        <Stat
          label="Cost / 1k docs"
          value={usd(run.cost_per_1k_docs_usd)}
          hint={`run total ${usd(run.total_cost_usd)}`}
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="What if the review threshold were different?" className="lg:col-span-2">
          <ThresholdChart rows={run.rows} threshold={chosen} />
          <div className="mt-3 flex flex-wrap items-center gap-4 text-sm">
            <input
              type="range"
              min={0.5}
              max={0.99}
              step={0.01}
              value={chosen}
              onChange={(e) => setThreshold(Number(e.target.value))}
              className="w-64 accent-teal-700"
              aria-label="Review threshold"
            />
            <span>
              At <strong>{pct(chosen)}</strong>: {pct(atChosen?.stp)} straight-through,{" "}
              <span className={atChosen?.escaped ? "font-semibold text-rose-700" : ""}>
                {pct(atChosen?.escaped)} escaped errors
              </span>
            </span>
          </div>
          <p className="mt-2 text-xs text-slate-500">
            Computed from the per-document confidence and rule results below. Documents with a rule issue always go to
            review, whatever the threshold.
          </p>
        </Card>
        <Card title="Accuracy per field">
          <ul className="space-y-2" data-testid="per-field">
            {fields.map(([name, value]) => (
              <li key={name}>
                <div className="flex justify-between text-xs">
                  <span className="font-mono text-slate-700">{name}</span>
                  <span className="tabular-nums">{pct(value)}</span>
                </div>
                <div className="mt-0.5 h-1.5 overflow-hidden rounded-full bg-slate-100">
                  <div
                    className={`h-full ${value >= 0.95 ? "bg-emerald-500" : value >= 0.8 ? "bg-amber-400" : "bg-rose-500"}`}
                    style={{ width: `${value * 100}%` }}
                  />
                </div>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <Card title="Test documents" className="mt-6">
        <table className="w-full text-sm" data-testid="eval-rows">
          <thead>
            <tr className="text-left text-xs uppercase tracking-wide text-slate-500">
              <th className="pb-2 font-medium">Document</th>
              <th className="pb-2 font-medium">Result</th>
              <th className="pb-2 font-medium">Wrong fields (expected → extracted)</th>
              <th className="pb-2 text-right font-medium">Confidence</th>
              <th className="pb-2 text-right font-medium">Route</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {run.rows.map((row) => (
              <tr key={row.test_case_id} className="align-top">
                <td className="py-2 pr-3 font-mono text-xs">{row.filename}</td>
                <td className="py-2 pr-3">
                  <RowStatus row={row} />
                </td>
                <td className="py-2 pr-3 text-xs">
                  {row.wrong.map((w) => (
                    <div key={w.field}>
                      <span className="font-mono text-slate-700">{w.field}</span>: {fieldValue(w.expected)} →{" "}
                      <span className="text-rose-700">{fieldValue(w.actual)}</span>
                    </div>
                  ))}
                </td>
                <td className="py-2 text-right tabular-nums">{row.status === "caution" ? "–" : pct(row.confidence)}</td>
                <td className="py-2 text-right text-xs">
                  {row.status === "caution" ? (
                    "–"
                  ) : row.auto_approved ? (
                    <span className={row.status === "fail" ? "font-semibold text-rose-700" : "text-emerald-700"}>
                      straight through{row.status === "fail" && " (escaped)"}
                    </span>
                  ) : (
                    <span className="text-amber-700">review{row.has_issues && " · rule issue"}</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </AppShell>
  );
}
