"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import AppShell from "@/components/AppShell";
import ModelSelect from "@/components/ModelSelect";
import {
  Badge,
  Button,
  Card,
  ConfidenceBar,
  Empty,
  ErrorBox,
  Loading,
  PageHeader,
  Stat,
  StatusBadge,
} from "@/components/ui";
import { DOC_TYPE_LABEL, dateTime, pct, usd } from "@/lib/format";
import { useDocuments, useProcessSample, useSamples, useStats, useUpload } from "@/lib/hooks";

function Kpis() {
  const { data } = useStats();
  if (!data) return null;
  return (
    <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-5">
      <Stat label="Documents" value={data.documents} hint="processed so far" />
      <Stat label="Straight-through" value={pct(data.stp_rate)} hint="booked with no person involved" />
      <Stat label="Open review tasks" value={data.open_tasks} hint="waiting for a person" />
      <Stat label="Avg confidence" value={pct(data.avg_confidence)} hint="weakest required field" />
      <Stat label="Model cost" value={usd(data.total_cost_usd)} hint="at list prices" />
    </div>
  );
}

function AddDocument() {
  const router = useRouter();
  const upload = useUpload();
  const processSample = useProcessSample();
  const { data: samples = [] } = useSamples();
  const [model, setModel] = useState("");
  const waiting = samples.filter((s) => !s.processed);
  const open = (id: number) => router.push(`/documents/${id}`);

  return (
    <Card title="Add a document">
      <p className="mb-3 text-sm text-slate-500">
        Process one of the sample invoices that are still waiting in the mailbox, or upload your own PDF (max 4 MB).
      </p>
      <div className="mb-3 space-y-2" data-testid="sample-list">
        {waiting.slice(0, 5).map((sample) => (
          <div
            key={sample.filename}
            className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-2"
          >
            <div className="min-w-0">
              <div className="truncate font-mono text-xs text-slate-700">{sample.filename}</div>
              <div className="text-xs text-slate-400">{DOC_TYPE_LABEL[sample.doc_type]}</div>
            </div>
            <Button
              variant="secondary"
              disabled={processSample.isPending}
              onClick={() => processSample.mutate(sample.filename, { onSuccess: (doc) => open(doc.id) })}
            >
              Process
            </Button>
          </div>
        ))}
        {waiting.length === 0 && <p className="text-xs text-slate-500">All samples are processed.</p>}
      </div>
      <label className="block rounded-lg border border-dashed border-slate-300 p-4 text-center text-sm text-slate-500 hover:border-teal-600">
        <input
          type="file"
          accept="application/pdf"
          className="hidden"
          data-testid="upload-input"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) upload.mutate({ file, model: model || undefined }, { onSuccess: (doc) => open(doc.id) });
            e.target.value = "";
          }}
        />
        {upload.isPending ? "Extracting…" : "Upload a PDF invoice"}
      </label>
      <div className="mt-3 flex items-center gap-2 text-xs text-slate-500">
        Model: <ModelSelect value={model} onChange={setModel} allowDefault />
      </div>
      <p className="mt-2 text-xs text-slate-400">
        Unknown files use a live model if an API key is configured, otherwise the rules baseline.
      </p>
      <div className="mt-2">
        <ErrorBox error={upload.error ?? processSample.error} />
      </div>
    </Card>
  );
}

export default function InboxPage() {
  const { data, isLoading, error } = useDocuments();
  return (
    <AppShell>
      <PageHeader
        title="Inbox"
        subtitle="Supplier documents for Nordhafen Logistik GmbH. Confident extractions are booked straight through; the rest wait for a person."
      />
      <Kpis />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card title={`Documents (${data?.total ?? 0})`} className="lg:col-span-2">
          {isLoading && <Loading />}
          <ErrorBox error={error} />
          {data && data.items.length === 0 && <Empty>No documents yet.</Empty>}
          {data && data.items.length > 0 && (
            <table className="w-full text-sm" data-testid="documents-table">
              <thead>
                <tr className="text-left text-xs uppercase tracking-wide text-slate-500">
                  <th className="pb-2 font-medium">Document</th>
                  <th className="pb-2 font-medium">Status</th>
                  <th className="pb-2 font-medium">Confidence</th>
                  <th className="pb-2 font-medium">Arrived</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((doc) => (
                  <tr key={doc.id} className="hover:bg-slate-50">
                    <td className="py-2 pr-3">
                      <Link href={`/documents/${doc.id}`} className="font-medium text-teal-800 hover:underline">
                        {doc.filename}
                      </Link>
                      <div className="flex items-center gap-1.5 text-xs text-slate-400">
                        {doc.doc_type && DOC_TYPE_LABEL[doc.doc_type]} · {doc.model}
                        {doc.source === "upload" && <Badge tone="blue">upload</Badge>}
                      </div>
                    </td>
                    <td className="py-2 pr-3">
                      <StatusBadge status={doc.status} />
                    </td>
                    <td className="py-2 pr-3">{doc.confidence != null && <ConfidenceBar value={doc.confidence} />}</td>
                    <td className="py-2 text-xs text-slate-500">{dateTime(doc.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
        <AddDocument />
      </div>
    </AppShell>
  );
}
