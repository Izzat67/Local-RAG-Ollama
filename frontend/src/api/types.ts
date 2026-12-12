export interface Me {
  sub: string;
  email: string;
  name: string;
  groups: string[];
  role: "admin" | "user";
}

export interface Doc {
  id: string;
  filename: string;
  page_count: number;
  status: "processing" | "ready" | "failed";
  error: string;
  created_at: string;
  owner_email: string;
  is_mine: boolean;
}

export interface Source {
  document_id: string;
  filename: string;
  page: number;
  snippet: string;
}

export interface Health {
  status: "ok" | "degraded";
  ollama_reachable: boolean;
  models: Record<string, boolean>;
}

export type ChatEvent =
  | { type: "token"; text: string }
  | { type: "sources"; sources: Source[] }
  | { type: "done" }
  | { type: "error"; message: string };
