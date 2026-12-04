"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import AppShell from "@/components/AppShell";
import ModelSelect from "@/components/ModelSelect";
import { Badge, Button, Card, ErrorBox, Loading, PageHeader, Select } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { PROMPT_LABEL, dateTime, pct } from "@/lib/format";
import { usePromptVariants, usePublishVersion, useTemplate } from "@/lib/hooks";
import type { FieldDef, FieldType, TemplateDetail } from "@/lib/types";

const FIELD_TYPES: FieldType[] = ["string", "date", "number", "currency", "iban", "vatId"];

function Editor({ template, editable }: { template: TemplateDetail; editable: boolean }) {
  const latest = template.latest;
  const publish = usePublishVersion(template.id);
  const { data: variants = {} } = usePromptVariants();
  const [fields, setFields] = useState<FieldDef[]>(latest.fields);
  const [model, setModel] = useState(latest.model);
  const [prompt, setPrompt] = useState(latest.prompt_variant === "none" ? "v2-field-prompts" : latest.prompt_variant);
  const [threshold, setThreshold] = useState(latest.review_threshold);
  const [note, setNote] = useState("");

  const update = (index: number, change: Partial<FieldDef>) =>
    setFields(fields.map((f, i) => (i === index ? { ...f, ...change } : f)));

  return (
    <Card
      title={editable ? `Fields (editing creates version ${latest.version + 1})` : "Fields"}
      actions={
        editable && (
          <Button
            variant="secondary"
            onClick={() =>
              setFields([
                ...fields,
                { name: "newField", type: "string", prompt: "Describe the value to extract.", required: false },
              ])
            }
          >
            + Add field
          </Button>
        )
      }
    >
      <table className="w-full text-sm" data-testid="template-fields">
        <thead>
          <tr className="text-left text-xs uppercase tracking-wide text-slate-500">
            <th className="pb-2 font-medium">Field name</th>
            <th className="pb-2 font-medium">Type</th>
            <th className="pb-2 font-medium">Required</th>
            <th className="pb-2 font-medium">Prompt (what the model is told)</th>
            {editable && <th />}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {fields.map((field, i) => (
            <tr key={i} className="align-top">
              <td className="py-2 pr-2">
                <input
                  disabled={!editable}
                  value={field.name}
                  onChange={(e) => update(i, { name: e.target.value })}
                  className="w-40 rounded border border-slate-200 px-2 py-1 font-mono text-xs disabled:border-transparent disabled:bg-transparent"
                />
              </td>
              <td className="py-2 pr-2">
                <Select
                  disabled={!editable}
                  value={field.type}
                  onChange={(e) => update(i, { type: e.target.value as FieldType })}
                >
                  {FIELD_TYPES.map((t) => (
                    <option key={t}>{t}</option>
                  ))}
                </Select>
              </td>
              <td className="py-2 pr-2 text-center">
                <input
                  type="checkbox"
                  disabled={!editable}
                  checked={field.required}
                  onChange={(e) => update(i, { required: e.target.checked })}
                />
              </td>
              <td className="py-2 pr-2">
                <textarea
                  disabled={!editable}
                  value={field.prompt}
                  rows={2}
                  onChange={(e) => update(i, { prompt: e.target.value })}
                  className="w-full rounded border border-slate-200 px-2 py-1 text-xs disabled:resize-none disabled:border-transparent disabled:bg-transparent"
                />
              </td>
              {editable && (
                <td className="py-2">
                  <button
                    className="text-xs text-rose-600 hover:underline"
                    onClick={() => setFields(fields.filter((_, j) => j !== i))}
                  >
                    remove
                  </button>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>

      <div className="mt-5 grid gap-4 border-t border-slate-100 pt-4 md:grid-cols-3">
        <label className="text-sm text-slate-600">
          <div className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-500">Extraction model</div>
          {editable ? (
            <ModelSelect value={model} onChange={setModel} />
          ) : (
            <span className="font-mono text-xs">{model}</span>
          )}
        </label>
        <label className="text-sm text-slate-600">
          <div className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-500">Prompt style</div>
          <Select disabled={!editable} value={prompt} onChange={(e) => setPrompt(e.target.value)}>
            {Object.entries(variants).map(([key, description]) => (
              <option key={key} value={key} title={description}>
                {PROMPT_LABEL[key] ?? key}
              </option>
            ))}
          </Select>
        </label>
        <label className="text-sm text-slate-600">
          <div className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-500">
            Review threshold: {pct(threshold)}
          </div>
          <input
            type="range"
            min={0.5}
            max={0.99}
            step={0.01}
            disabled={!editable}
            value={threshold}
            onChange={(e) => setThreshold(Number(e.target.value))}
            className="w-full accent-teal-700"
          />
        </label>
      </div>
      {editable && (
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <input
            placeholder="What changed and why (version note)"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            className="min-w-72 flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
          <Button
            disabled={publish.isPending}
            onClick={() => publish.mutate({ fields, model, prompt_variant: prompt, review_threshold: threshold, note })}
          >
            Publish version {latest.version + 1}
          </Button>
        </div>
      )}
      <div className="mt-3">
        <ErrorBox error={publish.error} />
      </div>
    </Card>
  );
}

export default function TemplatePage() {
  const id = Number(useParams<{ id: string }>().id);
  const { user } = useAuth();
  const { data: template, isLoading, error } = useTemplate(id);

  if (isLoading)
    return (
      <AppShell>
        <Loading />
      </AppShell>
    );
  if (!template)
    return (
      <AppShell>
        <ErrorBox error={error} />
      </AppShell>
    );

  return (
    <AppShell>
      <PageHeader
        title={template.name}
        subtitle={`${template.description} Document type: ${template.doc_type}. ${template.test_cases} labelled test documents.`}
      />
      <div className="grid gap-6 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <Editor key={template.latest.id} template={template} editable={user?.role === "builder"} />
        </div>
        <div className="space-y-6">
          <Card title="Versions">
            <ol className="space-y-3">
              {template.history.map((v) => (
                <li key={v.id} className="text-sm">
                  <div className="flex items-center gap-2">
                    <Badge tone={v.id === template.latest.id ? "teal" : "gray"}>v{v.version}</Badge>
                    <span className="text-xs text-slate-500">
                      {dateTime(v.published_at)} · {v.published_by}
                    </span>
                  </div>
                  <div className="mt-1 text-xs text-slate-600">
                    {v.model} · {PROMPT_LABEL[v.prompt_variant] ?? v.prompt_variant} · review below{" "}
                    {pct(v.review_threshold)}
                  </div>
                  {v.note && <div className="text-xs italic text-slate-500">{v.note}</div>}
                </li>
              ))}
            </ol>
          </Card>
          <Card title="JSON schema (structured output)">
            <pre className="max-h-[28rem] overflow-auto rounded-lg bg-slate-900 p-3 font-mono text-[11px] text-slate-100">
              {JSON.stringify(template.json_schema, null, 2)}
            </pre>
          </Card>
        </div>
      </div>
    </AppShell>
  );
}
