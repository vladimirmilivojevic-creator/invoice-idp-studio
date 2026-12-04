"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import AppShell from "@/components/AppShell";
import PdfPreview from "@/components/PdfPreview";
import { Button, Card, ConfidenceBar, ErrorBox, Loading, PageHeader } from "@/components/ui";
import { pct } from "@/lib/format";
import { useCompleteTask, useDocument, useTask } from "@/lib/hooks";
import type { DocumentDetail, FieldValue, ReviewTask } from "@/lib/types";

function ReviewForm({ task, doc }: { task: ReviewTask; doc: DocumentDetail }) {
  const router = useRouter();
  const complete = useCompleteTask();
  const extraction = doc.extractions[0];
  // Form state starts from the model's values; every edit is a correction the API counts.
  const [values, setValues] = useState<Record<string, string>>(() =>
    Object.fromEntries(doc.fields.map((f) => [f.name, String(extraction.fields[f.name] ?? "")])),
  );
  const [comment, setComment] = useState("");

  const submit = async (decision: "approved" | "rejected") => {
    const fields: Record<string, FieldValue> = Object.fromEntries(
      doc.fields.map((f) => [f.name, values[f.name].trim() === "" ? null : values[f.name].trim()]),
    );
    // mutateAsync, not mutate(..., { onSuccess }): the refetched task is "completed", which unmounts
    // this form, and per-call callbacks of an unmounted component never run.
    try {
      await complete.mutateAsync({ id: task.id, decision, fields, comment });
      router.push(`/documents/${doc.id}`);
    } catch {
      // the error is shown from complete.error
    }
  };

  return (
    <Card title="Check and correct the fields">
      <ul className="mb-4 space-y-1 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
        {task.reasons.map((r) => (
          <li key={r}>• {r}</li>
        ))}
      </ul>
      <div className="space-y-3">
        {doc.fields.map((field) => {
          const confidence = extraction.field_confidence[field.name] ?? 0;
          const issues = extraction.issues.filter((i) => i.field === field.name);
          const flagged = confidence < 0.8 || issues.length > 0;
          return (
            <div key={field.name} className={`rounded-lg p-2 ${flagged ? "bg-amber-50 ring-1 ring-amber-200" : ""}`}>
              <div className="mb-1 flex items-center justify-between">
                <label htmlFor={field.name} className="font-mono text-xs text-slate-700">
                  {field.name}
                  {field.required && <span className="text-rose-500">*</span>}
                  <span className="ml-2 font-sans text-slate-400">{field.prompt}</span>
                </label>
                <ConfidenceBar value={confidence} />
              </div>
              <input
                id={field.name}
                value={values[field.name]}
                onChange={(e) => setValues({ ...values, [field.name]: e.target.value })}
                className="w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm focus:border-teal-600 focus:outline-none"
              />
              {issues.map((issue) => (
                <p key={issue.rule} className="mt-1 text-xs text-rose-600">
                  {issue.message}
                </p>
              ))}
            </div>
          );
        })}
      </div>
      <textarea
        placeholder="Comment (optional), e.g. why you rejected it"
        value={comment}
        onChange={(e) => setComment(e.target.value)}
        className="mt-4 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm"
        rows={2}
      />
      <div className="mt-3 flex gap-2">
        <Button disabled={complete.isPending} onClick={() => submit("approved")}>
          Approve and book
        </Button>
        <Button variant="danger" disabled={complete.isPending} onClick={() => submit("rejected")}>
          Reject
        </Button>
      </div>
      <div className="mt-3">
        <ErrorBox error={complete.error} />
      </div>
    </Card>
  );
}

export default function ReviewTaskPage() {
  const id = Number(useParams<{ id: string }>().id);
  const { data: task, error: taskError } = useTask(id);
  const { data: doc } = useDocument(task?.document_id ?? 0);

  if (taskError)
    return (
      <AppShell>
        <ErrorBox error={taskError} />
      </AppShell>
    );
  if (!task || !doc || doc.id !== task.document_id)
    return (
      <AppShell>
        <Loading />
      </AppShell>
    );

  return (
    <AppShell>
      <PageHeader
        title={`Review: ${task.filename}`}
        subtitle={`Document confidence ${pct(task.confidence)} after the rules · extracted by ${doc.extractions[0]?.model}`}
      />
      {task.status !== "open" ? (
        <Card>
          This task is completed.{" "}
          <Link href={`/documents/${doc.id}`} className="text-teal-700 hover:underline">
            Open the document →
          </Link>
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card title="Document">
            <PdfPreview documentId={doc.id} height={820} />
          </Card>
          <ReviewForm task={task} doc={doc} />
        </div>
      )}
    </AppShell>
  );
}
