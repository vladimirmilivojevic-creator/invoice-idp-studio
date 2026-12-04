"use client";

import Link from "next/link";
import { useState } from "react";
import AppShell from "@/components/AppShell";
import { Badge, Card, ConfidenceBar, Empty, ErrorBox, Loading, PageHeader } from "@/components/ui";
import { DOC_TYPE_LABEL, dateTime } from "@/lib/format";
import { useTasks } from "@/lib/hooks";

export default function ReviewQueuePage() {
  const [tab, setTab] = useState<"open" | "completed">("open");
  const { data: tasks, isLoading, error } = useTasks(tab);

  return (
    <AppShell>
      <PageHeader
        title="Review tasks"
        subtitle="Low-confidence extractions and documents that broke a rule. A person checks the fields against the PDF, corrects them and approves or rejects."
      />
      <div className="mb-4 flex gap-2">
        {(["open", "completed"] as const).map((name) => (
          <button
            key={name}
            onClick={() => setTab(name)}
            className={`rounded-md px-3 py-1.5 text-sm font-medium capitalize ${
              tab === name ? "bg-teal-700 text-white" : "bg-white text-slate-600 ring-1 ring-slate-200"
            }`}
          >
            {name}
          </button>
        ))}
      </div>
      <Card>
        {isLoading && <Loading />}
        <ErrorBox error={error} />
        {tasks && tasks.length === 0 && <Empty>No {tab} tasks. 🎉</Empty>}
        {tasks && tasks.length > 0 && (
          <table className="w-full text-sm" data-testid="task-table">
            <thead>
              <tr className="text-left text-xs uppercase tracking-wide text-slate-500">
                <th className="pb-2 font-medium">Document</th>
                <th className="pb-2 font-medium">Why a person is needed</th>
                <th className="pb-2 font-medium">Confidence</th>
                <th className="pb-2 font-medium">{tab === "open" ? "Waiting since" : "Decision"}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {tasks.map((task) => (
                <tr key={task.id} className="align-top hover:bg-slate-50">
                  <td className="py-2 pr-3">
                    <Link
                      href={tab === "open" ? `/review/${task.id}` : `/documents/${task.document_id}`}
                      className="font-medium text-teal-800 hover:underline"
                    >
                      {task.filename}
                    </Link>
                    <div className="text-xs text-slate-400">{task.doc_type && DOC_TYPE_LABEL[task.doc_type]}</div>
                  </td>
                  <td className="py-2 pr-3 text-xs text-slate-600">
                    {task.reasons.map((r) => (
                      <div key={r}>{r}</div>
                    ))}
                  </td>
                  <td className="py-2 pr-3">
                    <ConfidenceBar value={task.confidence} />
                  </td>
                  <td className="py-2 text-xs text-slate-500">
                    {tab === "open" ? (
                      dateTime(task.created_at)
                    ) : (
                      <>
                        <Badge tone={task.decision === "approved" ? "green" : "red"}>{task.decision}</Badge>
                        <div className="mt-1">
                          {task.completed_by} · {task.corrections} correction{task.corrections === 1 ? "" : "s"}
                        </div>
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </AppShell>
  );
}
