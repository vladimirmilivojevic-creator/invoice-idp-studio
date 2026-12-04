import type { DocStatus, FieldValue } from "./types";

export const pct = (value: number | null | undefined, digits = 0) =>
  value == null ? "–" : `${(value * 100).toFixed(digits)}%`;

export const usd = (value: number) =>
  value === 0 ? "$0" : value < 0.01 ? `$${value.toFixed(5)}` : `$${value.toFixed(2)}`;

export const ms = (value: number) => (value >= 1000 ? `${(value / 1000).toFixed(1)} s` : `${Math.round(value)} ms`);

export const dateTime = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }) : "–";

export const fieldValue = (value: FieldValue | undefined) =>
  value === null || value === undefined || value === "" ? "—" : String(value);

export const STATUS_LABEL: Record<DocStatus, string> = {
  in_review: "In review",
  auto_approved: "Booked automatically",
  approved: "Booked after review",
  rejected: "Rejected",
};

export const DOC_TYPE_LABEL: Record<string, string> = { invoice: "Invoice", credit_note: "Credit note" };

export const PROMPT_LABEL: Record<string, string> = {
  "v1-basic": "v1 · field names only",
  "v2-field-prompts": "v2 · field prompts + rules",
  none: "no prompt",
};

export const MODE_LABEL: Record<string, string> = {
  replay: "recorded response",
  live: "live API call",
  rules: "rules baseline",
};
