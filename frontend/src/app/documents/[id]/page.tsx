"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import AppShell from "@/components/AppShell";
import BpmnDiagram from "@/components/BpmnDiagram";
import FieldTable from "@/components/FieldTable";
import ModelSelect from "@/components/ModelSelect";
import PdfPreview from "@/components/PdfPreview";
import { Badge, Button, ButtonLink, Card, ErrorBox, Loading, PageHeader, Select, StatusBadge } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { DOC_TYPE_LABEL, MODE_LABEL, PROMPT_LABEL, dateTime, fieldValue, ms, pct, usd } from "@/lib/format";
import { useDocument, usePromptVariants, useRerun, useSaveTestCase } from "@/lib/hooks";
import type { DocumentDetail } from "@/lib/types";

function CompareModels({ doc }: { doc: DocumentDetail }) {
  const { user } = useAuth();
  const rerun = useRerun(doc.id);
  const { data: variants = {} } = usePromptVariants();
  const [model, setModel] = useState("gemini-3.8-flash");
  const [prompt, setPrompt] = useState("v2-field-prompts");

  return (
    <Card
      title="Compare models and prompts on this document"
      actions={
        user?.role === "builder" && (
          <>
            <ModelSelect value={model} onChange={setModel} />
            <Select value={prompt} onChange={(e) => setPrompt(e.target.value)} aria-label="Prompt variant">
              {Object.keys(variants).map((v) => (
                <option key={v} value={v}>
                  {PROMPT_LABEL[v] ?? v}
                </option>
              ))}
            </Select>
            <Button disabled={rerun.isPending} onClick={() => rerun.mutate({ model, prompt_variant: prompt })}>
              {rerun.isPending ? "Extracting…" : "Run"}
            </Button>
          </>
        )
      }
    >
      <ErrorBox error={rerun.error} />
      <div className="overflow-x-auto">
        <table className="w-full text-sm" data-testid="compare-table">
          <thead>
            <tr className="text-left align-bottom text-xs text-slate-500">
              <th className="pb-2 pr-3 font-medium">Field</th>
              {doc.extractions.map((e, i) => (
                <th key={e.id} className="pb-2 pr-3 font-medium">
                  <div className="text-slate-800">{e.model}</div>
                  <div>{PROMPT_LABEL[e.prompt_variant] ?? e.prompt_variant}</div>
                  <div>
                    {MODE_LABEL[e.mode]} · {ms(e.latency_ms)} · {usd(e.cost_usd)}
                  </div>
                  {i === 0 && <Badge tone="teal">decided the route</Badge>}
                </th>
              ))}
              {doc.expected && <th className="pb-2 font-medium text-slate-800">Expected (test case)</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {doc.fields.map((field) => (
              <tr key={field.name}>
                <td className="py-1.5 pr-3 font-mono text-xs text-slate-600">{field.name}</td>
                {doc.extractions.map((e) => {
                  const wrong =
                    doc.expected && String(doc.expected[field.name] ?? "") !== String(e.fields[field.name] ?? "");
                  return (
                    <td key={e.id} className={`py-1.5 pr-3 ${wrong ? "bg-rose-50 text-rose-800" : ""}`}>
                      {fieldValue(e.fields[field.name])}
                    </td>
                  );
                })}
                {doc.expected && <td className="py-1.5 text-slate-500">{fieldValue(doc.expected[field.name])}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {doc.extractions.some((e) => e.note) && (
        <ul className="mt-3 space-y-1 text-xs text-amber-700">
          {doc.extractions
            .filter((e) => e.note)
            .map((e) => (
              <li key={e.id}>Note: {e.note}</li>
            ))}
        </ul>
      )}
    </Card>
  );
}

export default function DocumentPage() {
  const id = Number(useParams<{ id: string }>().id);
  const { user } = useAuth();
  const { data: doc, isLoading, error } = useDocument(id);
  const saveCase = useSaveTestCase(id);

  if (isLoading)
    return (
      <AppShell>
        <Loading />
      </AppShell>
    );
  if (!doc)
    return (
      <AppShell>
        <ErrorBox error={error} />
      </AppShell>
    );

  const routing = doc.extractions[0];
  const task = doc.review_task;
  const idpResult = routing && {
    extractedFields: routing.fields,
    fieldConfidence: routing.field_confidence,
    confidence: routing.confidence,
    issues: routing.issues,
  };
  const booked = doc.status === "approved" || doc.status === "auto_approved";

  return (
    <AppShell>
      <PageHeader
        title={doc.filename}
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            <StatusBadge status={doc.status} />
            {doc.doc_type && <Badge>{DOC_TYPE_LABEL[doc.doc_type]}</Badge>}
            <span>
              {doc.page_count} page{doc.page_count === 1 ? "" : "s"} · arrived {dateTime(doc.created_at)}
              {doc.uploaded_by && ` · by ${doc.uploaded_by}`}
            </span>
          </span>
        }
        actions={
          <>
            {task?.status === "open" && <ButtonLink href={`/review/${task.id}`}>Open review task →</ButtonLink>}
            {user?.role === "builder" && booked && !doc.expected && (
              <Button variant="secondary" disabled={saveCase.isPending} onClick={() => saveCase.mutate()}>
                Save as test case
              </Button>
            )}
          </>
        }
      />
      <ErrorBox error={saveCase.error} />

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Document">
          <PdfPreview documentId={doc.id} />
        </Card>
        <div className="space-y-6">
          {routing && (
            <Card
              title="Extracted fields"
              actions={
                <span className="text-xs text-slate-500">
                  {routing.model} · {MODE_LABEL[routing.mode]} · template v{routing.template_version} · document
                  confidence <strong>{pct(routing.confidence)}</strong>
                </span>
              }
            >
              <FieldTable fields={doc.fields} extraction={routing} expected={doc.expected} />
              {doc.expected && (
                <p className="mt-3 text-xs text-slate-500">
                  This file is in the labelled set, so the expected output is shown next to the extraction.
                </p>
              )}
            </Card>
          )}
          {task && (
            <Card title="Human review">
              <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">
                {task.reasons.map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ul>
              {task.status === "completed" ? (
                <p className="mt-3 text-sm text-slate-600">
                  <strong className="capitalize">{task.decision}</strong> by {task.completed_by} on{" "}
                  {dateTime(task.completed_at)} with {task.corrections} correction{task.corrections === 1 ? "" : "s"}.
                  {task.comment && <span className="block italic text-slate-500">“{task.comment}”</span>}
                </p>
              ) : (
                <p className="mt-3 text-sm text-amber-700">Waiting for a reviewer.</p>
              )}
            </Card>
          )}
        </div>
      </div>

      <div className="mt-6 space-y-6">
        <Card
          title="Path through the process"
          actions={
            <Link href="/process" className="text-xs text-teal-700 hover:underline">
              All documents →
            </Link>
          }
        >
          <BpmnDiagram path={doc.path} height={320} />
        </Card>
        <CompareModels doc={doc} />
        {idpResult && (
          <Card title="idpResult (process variable a BPMN process would receive)">
            <pre className="max-h-96 overflow-auto rounded-lg bg-slate-900 p-4 font-mono text-xs text-slate-100">
              {JSON.stringify(idpResult, null, 2)}
            </pre>
          </Card>
        )}
      </div>
    </AppShell>
  );
}
