import axios from "axios";
import type {
  Attachment,
  HealthStatus,
  MemoryFull,
  RecentItem,
  SearchHit,
  SearchRequest,
  SectionInfo,
} from "./types";

const http = axios.create({ baseURL: "/api" });

export interface AttachmentInput {
  filename: string;
  content_b64: string;
}

export interface CreateMemoryRequest {
  section: string;
  title: string;
  summary: string;
  raw?: string;
  tags?: string[];
  attachments?: AttachmentInput[];
}

export interface UpdateMemoryRequest {
  title?: string;
  tags?: string[];
}

export interface CreateMemoryResponse {
  id: string;
  section: string;
  raw_path: string;
  attachments: Attachment[];
}

export async function fetchHealth(): Promise<HealthStatus> {
  const { data } = await http.get<HealthStatus>("/health");
  return data;
}

export async function fetchSections(): Promise<SectionInfo[]> {
  const { data } = await http.get<SectionInfo[]>("/sections");
  return data;
}

export async function fetchRecent(
  section: string | null,
  limit = 20,
): Promise<RecentItem[]> {
  const { data } = await http.get<RecentItem[]>("/memories/recent", {
    params: { section: section ?? undefined, limit },
  });
  return data;
}

export async function searchMemories(req: SearchRequest): Promise<SearchHit[]> {
  const { data } = await http.post<SearchHit[]>("/memories/search", req);
  return data;
}

export async function fetchMemory(id: string): Promise<MemoryFull> {
  const { data } = await http.get<MemoryFull>(`/memories/${id}`);
  return data;
}

export async function createMemory(
  req: CreateMemoryRequest,
): Promise<CreateMemoryResponse> {
  const { data } = await http.post<CreateMemoryResponse>("/memories", req);
  return data;
}

export async function updateMemory(
  id: string,
  req: UpdateMemoryRequest,
): Promise<MemoryFull> {
  const { data } = await http.patch<MemoryFull>(`/memories/${id}`, req);
  return data;
}

export async function addAttachments(
  id: string,
  attachments: AttachmentInput[],
): Promise<MemoryFull> {
  const { data } = await http.post<MemoryFull>(
    `/memories/${id}/attachments`,
    { attachments },
  );
  return data;
}

export async function deleteMemory(id: string): Promise<void> {
  await http.delete(`/memories/${id}`);
}

export async function replaceSummary(
  id: string,
  summary: string,
): Promise<MemoryFull> {
  const { data } = await http.put<MemoryFull>(`/memories/${id}/summary`, {
    summary,
  });
  return data;
}

export async function removeAttachment(
  id: string,
  filename: string,
): Promise<void> {
  await http.delete(
    `/memories/${id}/attachments/${encodeURIComponent(filename)}`,
  );
}

export async function fileToBase64Input(file: File): Promise<AttachmentInput> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = reader.result as string;
      const b64 = result.split(",", 2)[1] ?? "";
      resolve({ filename: file.name, content_b64: b64 });
    };
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}
