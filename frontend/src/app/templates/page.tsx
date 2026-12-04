"use client";

import Link from "next/link";
import AppShell from "@/components/AppShell";
import { Badge, Card, Loading, PageHeader } from "@/components/ui";
import { PROMPT_LABEL, dateTime, pct } from "@/lib/format";
import { useTemplates } from "@/lib/hooks";

export default function TemplatesPage() {
  const { data: templates, isLoading } = useTemplates();
  return (
    <AppShell>
      <PageHeader
        title="Extraction templates"
        subtitle="One template per document type: the fields to extract, a prompt for each field, the model and the review threshold. Publishing creates a new version; old versions never change."
      />
      {isLoading && <Loading />}
      <div className="grid gap-6 md:grid-cols-2">
        {templates?.map((t) => (
          <Link key={t.id} href={`/templates/${t.id}`} className="block">
            <Card className="h-full transition hover:border-teal-600">
              <div className="flex items-start justify-between">
                <div>
                  <h2 className="text-lg font-semibold text-slate-900">{t.name}</h2>
                  <p className="text-sm text-slate-500">{t.description}</p>
                </div>
                <Badge tone="teal">v{t.latest.version}</Badge>
              </div>
              <dl className="mt-4 grid grid-cols-2 gap-y-2 text-sm">
                <dt className="text-slate-500">Fields</dt>
                <dd>{t.latest.fields.length}</dd>
                <dt className="text-slate-500">Model</dt>
                <dd className="font-mono text-xs">{t.latest.model}</dd>
                <dt className="text-slate-500">Prompt</dt>
                <dd>{PROMPT_LABEL[t.latest.prompt_variant] ?? t.latest.prompt_variant}</dd>
                <dt className="text-slate-500">Review below</dt>
                <dd>{pct(t.latest.review_threshold)} confidence</dd>
                <dt className="text-slate-500">Test cases</dt>
                <dd>{t.test_cases} labelled documents</dd>
                <dt className="text-slate-500">Published</dt>
                <dd>
                  {dateTime(t.latest.published_at)} by {t.latest.published_by}
                </dd>
              </dl>
            </Card>
          </Link>
        ))}
      </div>
    </AppShell>
  );
}
