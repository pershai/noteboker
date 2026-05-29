export interface SectionInfo {
  name: string;
  count: number;
}

export interface RecentItem {
  id: string;
  title: string;
  section: string;
  created_at: string;
  attachment_count: number;
}

export interface SearchHit {
  id: string;
  title: string;
  summary_snippet: string;
  score: number;
  section: string;
  tags: string[];
  attachment_count: number;
}

export interface Attachment {
  filename: string;
  size_bytes: number;
  relative_path: string;
}

export interface MemoryFull {
  id: string;
  section: string;
  title: string;
  summary: string;
  tags: string[];
  created_at: string;
  updated_at: string | null;
  raw_path: string;
  raw_content: string;
  attachments: Attachment[];
}

export interface HealthStatus {
  qdrant: string;
  collection_exists: boolean;
  memory_count: number;
  model: string;
  model_loaded: boolean;
}

export interface SearchRequest {
  query: string;
  section?: string | null;
  tags?: string[] | null;
  top_k?: number;
}
