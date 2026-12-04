"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import AppShell from "@/components/AppShell";
import { AccuracyCostChart } from "@/components/EvalCharts";
import ModelSelect from "@/components/ModelSelect";
import { Button, Card, Empty, ErrorBox, Loading, PageHeader, Select } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { PROMPT_LABEL, dateTime, ms, pct, usd } from "@/lib/format";
import { useEvalRuns, useModels, useRunEval, useTemplates } from "@/lib/hooks";
import type { EvalRun } from "@/lib/types";

/** Keep the newest run for each model + prompt pair. */
function latestPerChoice(runs: EvalRun[]): EvalRun[] {
  const seen = new Map<string, EvalRun>();
  for (const run of runs) {
    const key = `${run.model}|${run.prompt_variant}`;
    if (!seen.has(key)) seen.set(key, run);
  }
  return [...seen.values()].sort((a, b) => b.field_accuracy - a.field_accuracy);
}

function RunForm({ templateId }: { templateId: number }) {
  const router = useRouter();
  const run = useRunEval();
  const { data: models = [] } = useModels();
  const [model, setModel] = useState("rules-baseline");
  const prompts = models.find((m) => m.id === model)?.recorded_prompts ?? [];
  const [prompt, setPrompt] = useState("v2-field-prompts");
  const promptToSend = model === "rules-baseline" ? "none" : prompts.includes(prompt) ? prompt : (prompts[0] ?? prompt);

  return (
    <div className="flex flex-wrap items-center gap-2">
      <ModelSelect value={model} onChange={setModel} onlyRecorded />
      <Select
        value={promptToSend}
        disabled={model === "rules-baseline"}
        onChange={(e) => setPrompt(e.target.value)}
        aria-label="Prompt variant"
      >
        {model === "rules-baseline" ? (
          <option value="none">no prompt</option>
        ) : (
          prompts.map((p) => (
            <option key={p} value={p}>
              {PROMPT_LABEL[p] ?? p}
            </option>
          ))
        )}
      </Select>
      <Button
        disabled={run.isPending}
        onClick={() =>
          run.mutate(
            { template_id: templateId, model, prompt_variant: promptToSend },
            { onSuccess: (created) => router.push(`/evals/${created.id}`) },
          )
        }
      >
        {run.isPending ? "Running…" : "Run evaluation"}
      </Button>
      <ErrorBox error={run.error} />
    </div>
  );
}

export default function EvalBenchPage() {
  const { user } = useAuth();
  const { data: templates } = useTemplates();
  const { data: runs, isLoading } = useEvalRuns();
  const [templateId, setTemplateId] = useState(1);
  const template = templates?.find((t) => t.id === templateId);
  const shown = latestPerChoice((runs ?? []).filter((r) => r.template_id === templateId));

  return (
    <AppShell>
      <PageHeader
        title="Evaluation bench"
        subtitle="Every model and prompt runs against the labelled test documents of a template. Field-level accuracy, how many documents would go straight through, how many wrong ones would slip past review, latency and cost."
      />
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-2">
          {templates?.map((t) => (
            <button
              key={t.id}
              onClick={() => setTemplateId(t.id)}
              className={`rounded-md px-3 py-1.5 text-sm font-medium ${
                t.id === templateId ? "bg-teal-700 text-white" : "bg-white text-slate-600 ring-1 ring-slate-200"
              }`}
            >
              {t.name} ({t.test_cases} test docs)
            </button>
          ))}
        </div>
        {user?.role === "builder" && <RunForm templateId={templateId} />}
      </div>

      {isLoading && <Loading />}
      {!isLoading && shown.length === 0 && <Empty>No evaluation runs for this template yet.</Empty>}
      {shown.length > 0 && (
        <div className="space-y-6">
          <Card title="Accuracy vs cost (bubble size = latency)">
            <AccuracyCostChart runs={shown} />
          </Card>
          <Card title={`Latest run per model and prompt · review threshold ${pct(template?.latest.review_threshold)}`}>
            <div className="overflow-x-auto">
              <table className="w-full text-sm" data-testid="eval-table">
                <thead>
                  <tr className="text-left text-xs uppercase tracking-wide text-slate-500">
                    <th className="pb-2 font-medium">Model · prompt</th>
                    <th className="pb-2 text-right font-medium">Field accuracy</th>
                    <th className="pb-2 text-right font-medium">All fields right</th>
                    <th className="pb-2 text-right font-medium">Straight-through</th>
                    <th className="pb-2 text-right font-medium" title="Wrong documents that would skip review">
                      Escaped errors
                    </th>
                    <th className="pb-2 text-right font-medium">Latency avg / p95</th>
                    <th className="pb-2 text-right font-medium">Cost / 1k docs</th>
                    <th className="pb-2 text-right font-medium">Run</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {shown.map((run) => (
                    <tr key={run.id} className="hover:bg-slate-50">
                      <td className="py-2 pr-3">
                        <Link href={`/evals/${run.id}`} className="font-medium text-teal-800 hover:underline">
                          {run.model}
                        </Link>
                        <div className="text-xs text-slate-500">
                          {PROMPT_LABEL[run.prompt_variant] ?? run.prompt_variant}
                        </div>
                      </td>
                      <td className="py-2 text-right font-semibold tabular-nums">{pct(run.field_accuracy, 1)}</td>
                      <td className="py-2 text-right tabular-nums">{pct(run.document_accuracy)}</td>
                      <td className="py-2 text-right tabular-nums">{pct(run.stp_rate)}</td>
                      <td
                        className={`py-2 text-right tabular-nums ${run.escaped_error_rate > 0 ? "font-semibold text-rose-700" : ""}`}
                      >
                        {pct(run.escaped_error_rate)}
                      </td>
                      <td className="py-2 text-right tabular-nums">
                        {ms(run.avg_latency_ms)} / {ms(run.p95_latency_ms)}
                      </td>
                      <td className="py-2 text-right tabular-nums">{usd(run.cost_per_1k_docs_usd)}</td>
                      <td className="py-2 text-right text-xs text-slate-500">
                        #{run.id} · {dateTime(run.created_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-3 text-xs text-slate-500">
              Escaped errors: documents with at least one wrong field that were confident enough to skip the human
              review. This is the number to keep near zero; straight-through rate is the number to raise.
            </p>
          </Card>
        </div>
      )}
    </AppShell>
  );
}
