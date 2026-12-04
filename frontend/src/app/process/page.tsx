"use client";

import AppShell from "@/components/AppShell";
import BpmnDiagram from "@/components/BpmnDiagram";
import { Card, PageHeader, Stat } from "@/components/ui";
import { pct } from "@/lib/format";
import { useStats } from "@/lib/hooks";

export default function ProcessPage() {
  const { data: stats } = useStats();
  const counts = stats?.element_counts;
  return (
    <AppShell>
      <PageHeader
        title="Process"
        subtitle="The BPMN model of the flow. Every document records the elements it passed; the badges count documents per element."
        actions={
          <a
            href="/bpmn/invoice-idp.bpmn"
            download
            className="rounded-lg bg-white px-3 py-1.5 text-sm font-medium text-slate-700 ring-1 ring-slate-300 hover:bg-slate-50"
          >
            Download .bpmn (Camunda 8)
          </a>
        }
      />
      {stats && (
        <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-4">
          <Stat label="Arrived" value={counts?.invoice_received ?? 0} />
          <Stat label="Straight-through" value={pct(stats.stp_rate)} hint="booked without a person" />
          <Stat label="Human review" value={counts?.review_extraction ?? 0} hint={`${stats.open_tasks} still open`} />
          <Stat
            label="Corrections per review"
            value={stats.avg_corrections.toFixed(1)}
            hint="fields a person changed"
          />
        </div>
      )}
      <Card title="Supplier invoice processing">{counts && <BpmnDiagram counts={counts} height={460} />}</Card>
      <div className="mt-6 grid gap-6 md:grid-cols-2">
        <Card title="Gateway: Confident?">
          <p className="text-sm text-slate-600">
            The document goes straight through when its confidence (the weakest required field) is at or above the
            template&apos;s review threshold <em>and</em> no rule failed. In FEEL:
          </p>
          <pre className="mt-2 rounded-lg bg-slate-900 p-3 font-mono text-xs text-slate-100">
            = idpResult.confidence &gt;= reviewThreshold and count(idpResult.issues) = 0
          </pre>
        </Card>
        <Card title="How this maps to Camunda 8">
          <ul className="space-y-1 text-sm text-slate-600">
            <li>• Service tasks carry Zeebe job types: idp-classify, idp-extract, idp-validate, erp-post-invoice.</li>
            <li>• &quot;Review extraction&quot; is a Camunda user task for the accounts-payable group.</li>
            <li>• In this demo the API runs the steps itself and records the element ids for each document.</li>
          </ul>
        </Card>
      </div>
    </AppShell>
  );
}
