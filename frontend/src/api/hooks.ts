import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  addAttachments,
  createMemory,
  deleteMemory,
  fetchHealth,
  fetchMemory,
  fetchRecent,
  fetchSections,
  removeAttachment,
  replaceSummary,
  searchMemories,
  updateMemory,
  type AttachmentInput,
  type CreateMemoryRequest,
  type UpdateMemoryRequest,
} from "./client";
import type { SearchRequest } from "./types";

export function useHealth() {
  return useQuery({ queryKey: ["health"], queryFn: fetchHealth });
}

export function useSections() {
  return useQuery({ queryKey: ["sections"], queryFn: fetchSections });
}

export function useRecent(section: string | null, limit = 20) {
  return useQuery({
    queryKey: ["recent", section, limit],
    queryFn: () => fetchRecent(section, limit),
  });
}

export function useSearch(req: SearchRequest | null) {
  return useQuery({
    queryKey: ["search", req],
    queryFn: () => searchMemories(req!),
    enabled: req !== null && req.query.trim().length > 0,
  });
}

export function useMemory(id: string | undefined) {
  return useQuery({
    queryKey: ["memory", id],
    queryFn: () => fetchMemory(id!),
    enabled: !!id,
  });
}

export function useCreateMemory() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (req: CreateMemoryRequest) => createMemory(req),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["recent"] });
      qc.invalidateQueries({ queryKey: ["sections"] });
      qc.invalidateQueries({ queryKey: ["health"] });
    },
  });
}

export function useUpdateMemory(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (req: UpdateMemoryRequest) => updateMemory(id, req),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["memory", id] });
      qc.invalidateQueries({ queryKey: ["recent"] });
      qc.invalidateQueries({ queryKey: ["search"] });
    },
  });
}

export function useAddAttachments(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (attachments: AttachmentInput[]) =>
      addAttachments(id, attachments),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["memory", id] });
    },
  });
}

export function useReplaceSummary(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (summary: string) => replaceSummary(id, summary),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["memory", id] });
      qc.invalidateQueries({ queryKey: ["recent"] });
      qc.invalidateQueries({ queryKey: ["search"] });
    },
  });
}

export function useRemoveAttachment(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (filename: string) => removeAttachment(id, filename),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["memory", id] });
    },
  });
}

export function useDeleteMemory() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => deleteMemory(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["recent"] });
      qc.invalidateQueries({ queryKey: ["sections"] });
      qc.invalidateQueries({ queryKey: ["search"] });
      qc.invalidateQueries({ queryKey: ["health"] });
    },
  });
}
