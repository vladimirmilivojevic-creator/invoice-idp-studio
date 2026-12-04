import { fieldValue } from "@/lib/format";
import type { Extraction, FieldDef, FieldValue } from "@/lib/types";
import { ConfidenceBar } from "./ui";

/** Extracted values with confidence, rule issues and (for labelled documents) the expected value. */
export default function FieldTable({
  fields,
  extraction,
  expected,
  threshold = 0.8,
}: {
  fields: FieldDef[];
  extraction: Extraction;
  expected?: Record<string, FieldValue> | null;
  threshold?: number;
}) {
  return (
    <table className="w-full text-sm" data-testid="field-table">
      <thead>
        <tr className="text-left text-xs uppercase tracking-wide text-slate-500">
          <th className="pb-2 font-medium">Field</th>
          <th className="pb-2 font-medium">Value</th>
          <th className="pb-2 font-medium">Confidence</th>
          {expected && <th className="pb-2 font-medium">Expected</th>}
        </tr>
      </thead>
      <tbody className="divide-y divide-slate-100">
        {fields.map((field) => {
          const value = extraction.fields[field.name];
          const issues = extraction.issues.filter((issue) => issue.field === field.name);
          const want = expected?.[field.name];
          const matches = expected ? String(want ?? "") === String(value ?? "") : true;
          return (
            <tr key={field.name} className="align-top">
              <td className="py-2 pr-3">
                <div className="font-mono text-xs text-slate-700">
                  {field.name}
                  {field.required && <span className="text-rose-500">*</span>}
                </div>
                <div className="text-xs text-slate-400">{field.type}</div>
              </td>
              <td className="py-2 pr-3">
                <div className="font-medium text-slate-900">{fieldValue(value)}</div>
                {issues.map((issue) => (
                  <div key={issue.rule} className="mt-0.5 text-xs text-rose-600">
                    {issue.rule}: {issue.message}
                  </div>
                ))}
              </td>
              <td className="py-2 pr-3">
                <ConfidenceBar value={extraction.field_confidence[field.name] ?? 0} threshold={threshold} />
              </td>
              {expected && (
                <td className={`py-2 text-xs ${matches ? "text-emerald-700" : "text-rose-700"}`}>
                  {matches ? "✓ match" : `✗ ${fieldValue(want)}`}
                </td>
              )}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
