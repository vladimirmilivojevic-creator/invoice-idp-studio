"use client";

// Data hooks (TanStack Query). Mutations invalidate what they change, so every page stays fresh.

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api";
import type {
  DocumentDetail,
  DocumentPage,
  EvalRun,
  EvalRunDetail,
  Extraction,
  FieldDef,
  FieldValue,
  Model,
  ReviewTask,
  Sample,
  Stats,
  Template,
  TemplateDetail,
  TemplateVersion,
} from "./types";

const json = (body: unknown) => ({ method: "POST", body: JSON.stringify(body) });

export const useStats = () => useQuery({ queryKey: ["stats"], queryFn: () => api<Stats>("/api/stats") });

export const useDocuments = (status?: string) =>
  useQuery({
    queryKey: ["documents", status ?? "all"],
    queryFn: () => api<DocumentPage>(`/api/documents?limit=100${status ? `&status=${status}` : ""}`),
  });

export const useDocument = (id: number) =>
  useQuery({
    queryKey: ["document", id],
    queryFn: () => api<DocumentDetail>(`/api/documents/${id}`),
    enabled: id > 0,
  });

export const useSamples = () => useQuery({ queryKey: ["samples"], queryFn: () => api<Sample[]>("/api/samples") });

export const useTasks = (status: "open" | "completed") =>
  useQuery({ queryKey: ["tasks", status], queryFn: () => api<ReviewTask[]>(`/api/review-tasks?status=${status}`) });

export const useTask = (id: number) =>
  useQuery({ queryKey: ["tasks", "one", id], queryFn: () => api<ReviewTask>(`/api/review-tasks/${id}`) });

export const useTemplates = () =>
  useQuery({ queryKey: ["templates"], queryFn: () => api<Template[]>("/api/templates") });

export const useTemplate = (id: number) =>
  useQuery({ queryKey: ["template", id], queryFn: () => api<TemplateDetail>(`/api/templates/${id}`) });

export const useModels = () =>
  useQuery({ queryKey: ["models"], queryFn: () => api<Model[]>("/api/models"), staleTime: 300_000 });

export const usePromptVariants = () =>
  useQuery({
    queryKey: ["prompt-variants"],
    queryFn: () => api<Record<string, string>>("/api/prompt-variants"),
    staleTime: Infinity,
  });

export const useEvalRuns = () => useQuery({ queryKey: ["evals"], queryFn: () => api<EvalRun[]>("/api/evals") });

export const useEvalRun = (id: number) =>
  useQuery({ queryKey: ["eval", id], queryFn: () => api<EvalRunDetail>(`/api/evals/${id}`) });

/** After the process moved a document, every list and counter may have changed. */
function useRefreshProcess() {
  const client = useQueryClient();
  return () =>
    Promise.all(
      ["documents", "document", "stats", "samples", "tasks"].map((key) =>
        client.invalidateQueries({ queryKey: [key] }),
      ),
    );
}

export function useUpload() {
  const refresh = useRefreshProcess();
  return useMutation({
    mutationFn: ({ file, model }: { file: File; model?: string }) => {
      const form = new FormData();
      form.append("file", file);
      if (model) form.append("model", model);
      return api<DocumentDetail>("/api/documents", { method: "POST", body: form });
    },
    onSuccess: refresh,
  });
}

export function useProcessSample() {
  const refresh = useRefreshProcess();
  return useMutation({
    mutationFn: (filename: string) =>
      api<DocumentDetail>(`/api/samples/${encodeURIComponent(filename)}/process`, { method: "POST" }),
    onSuccess: refresh,
  });
}

export function useCompleteTask() {
  const refresh = useRefreshProcess();
  return useMutation({
    mutationFn: (args: {
      id: number;
      decision: "approved" | "rejected";
      fields: Record<string, FieldValue>;
      comment: string;
    }) => api<ReviewTask>(`/api/review-tasks/${args.id}/complete`, json(args)),
    onSuccess: refresh,
  });
}

export function useRerun(documentId: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { model: string; prompt_variant: string }) =>
      api<Extraction>(`/api/documents/${documentId}/extractions`, json(body)),
    onSuccess: () => client.invalidateQueries({ queryKey: ["document", documentId] }),
  });
}

export function useSaveTestCase(documentId: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => api<{ test_case_id: number }>(`/api/documents/${documentId}/test-case`, { method: "POST" }),
    onSuccess: () => client.invalidateQueries(),
  });
}

export function usePublishVersion(templateId: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: {
      fields: FieldDef[];
      model: string;
      prompt_variant: string;
      review_threshold: number;
      note: string;
    }) => api<TemplateVersion>(`/api/templates/${templateId}/versions`, json(body)),
    onSuccess: () => client.invalidateQueries(),
  });
}

export function useRunEval() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { template_id: number; model: string; prompt_variant: string }) =>
      api<EvalRunDetail>("/api/evals", json(body)),
    onSuccess: () => client.invalidateQueries({ queryKey: ["evals"] }),
  });
}
