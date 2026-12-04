// Mirrors the Pydantic response models in backend/app/schemas.py.

export type Role = "builder" | "reviewer";
export type DocStatus = "in_review" | "auto_approved" | "approved" | "rejected";
export type FieldType = "string" | "date" | "number" | "currency" | "iban" | "vatId";
export type FieldValue = string | number | null;

export interface Me {
  id: number;
  email: string;
  full_name: string;
  role: Role;
}

export interface FieldDef {
  name: string;
  type: FieldType;
  prompt: string;
  required: boolean;
}

export interface Issue {
  field: string;
  rule: string;
  message: string;
}

export interface Extraction {
  id: number;
  model: string;
  prompt_variant: string;
  mode: "replay" | "live" | "rules";
  template_version: number;
  fields: Record<string, FieldValue>;
  field_confidence: Record<string, number>;
  issues: Issue[];
  confidence: number;
  latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  note: string;
  created_at: string;
}

export interface DocumentSummary {
  id: number;
  filename: string;
  doc_type: string | null;
  status: DocStatus;
  source: "sample" | "upload";
  confidence: number | null;
  model: string | null;
  review_task_id: number | null;
  created_at: string;
  completed_at: string | null;
}

export interface ReviewTask {
  id: number;
  document_id: number;
  filename: string;
  doc_type: string | null;
  status: "open" | "completed";
  reasons: string[];
  confidence: number;
  decision: "approved" | "rejected" | null;
  corrected_fields: Record<string, FieldValue> | null;
  corrections: number;
  comment: string;
  completed_by: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface DocumentDetail extends DocumentSummary {
  size_bytes: number;
  page_count: number;
  text: string;
  path: string[];
  final_fields: Record<string, FieldValue> | null;
  fields: FieldDef[];
  extractions: Extraction[];
  review_task: ReviewTask | null;
  expected: Record<string, FieldValue> | null;
  uploaded_by: string | null;
}

export interface DocumentPage {
  items: DocumentSummary[];
  total: number;
}

export interface Sample {
  filename: string;
  doc_type: string;
  processed: boolean;
}

export interface TemplateVersion {
  id: number;
  version: number;
  fields: FieldDef[];
  model: string;
  prompt_variant: string;
  review_threshold: number;
  note: string;
  published_by: string | null;
  published_at: string;
}

export interface Template {
  id: number;
  doc_type: string;
  name: string;
  description: string;
  latest: TemplateVersion;
  versions: number;
  test_cases: number;
}

export interface TemplateDetail extends Template {
  history: TemplateVersion[];
  json_schema: Record<string, unknown>;
}

export interface Model {
  id: string;
  label: string;
  provider: "gemini" | "openai" | "rules";
  input_usd_per_m: number;
  output_usd_per_m: number;
  live: boolean;
  recorded_prompts: string[];
}

export interface EvalRow {
  test_case_id: number;
  filename: string;
  status: "pass" | "fail" | "caution";
  fields: number;
  wrong: { field: string; expected: FieldValue; actual: FieldValue }[];
  confidence: number;
  has_issues: boolean;
  auto_approved: boolean;
  latency_ms: number;
  cost_usd: number;
}

export interface EvalRun {
  id: number;
  template_id: number;
  template_version: number;
  model: string;
  prompt_variant: string;
  review_threshold: number;
  documents: number;
  skipped: number;
  field_accuracy: number;
  document_accuracy: number;
  stp_rate: number;
  escaped_error_rate: number;
  avg_latency_ms: number;
  p95_latency_ms: number;
  total_cost_usd: number;
  cost_per_1k_docs_usd: number;
  created_at: string;
}

export interface EvalRunDetail extends EvalRun {
  per_field: Record<string, number>;
  rows: EvalRow[];
}

export interface Stats {
  documents: number;
  by_status: Partial<Record<DocStatus, number>>;
  stp_rate: number;
  open_tasks: number;
  avg_confidence: number;
  total_cost_usd: number;
  avg_corrections: number;
  element_counts: Record<string, number>;
}
