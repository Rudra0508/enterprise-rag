const BASE = "/api/v1";

export type Role = "viewer" | "editor" | "admin";
export interface User { id: string; email: string; display_name: string }
export interface Workspace { id: string; name: string; role: Role }
export interface KnowledgeBase { id: string; name: string; description: string | null; archived: boolean }
export interface Member { user_id: string; email: string; display_name: string; role: Role }
export interface Doc {
  id: string; filename: string; size_bytes: number; status: string;
  error: string | null; page_count: number | null; chunk_count: number | null;
}
export interface Citation {
  document_id: string; filename: string; page: number | null; heading?: string | null; chunk_id: string; quote: string;
}
export interface Summary { attempts: number; queries: string[]; model_calls: number }
export interface Message {
  id: string; role: "user" | "assistant"; content: string; citations: Citation[];
  insufficient_evidence: boolean; summary?: Summary; response_seconds?: number;
}
export interface Conversation { id: string; knowledge_base_id: string; title: string }
export interface ChatReply {
  conversation_id: string; message_id: string; answer: string; insufficient_evidence: boolean;
  citations: Citation[]; retrieval_summary: Summary;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

let accessToken: string | null = null;
let onSessionLost: () => void = () => {};
let refreshing: Promise<boolean> | null = null;

export const setSessionLostHandler = (fn: () => void) => { onSessionLost = fn; };

/** Asks for a new access token using the httpOnly refresh cookie. */
export function refreshSession(): Promise<boolean> {
  refreshing ??= fetch(`${BASE}/auth/refresh`, { method: "POST", credentials: "include" })
    .then(async (res) => {
      if (!res.ok) return false;
      accessToken = (await res.json()).access_token;
      return true;
    })
    .catch(() => false)
    .finally(() => { refreshing = null; });
  return refreshing;
}

function messageFrom(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((d) => d?.msg ?? "Invalid input").join(". ");
  return "Something went wrong. Please try again.";
}

async function request<T>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  const headers = new Headers(init.headers);
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  if (typeof init.body === "string") headers.set("Content-Type", "application/json");
  const res = await fetch(BASE + path, { ...init, headers, credentials: "include" });
  if (res.status === 401 && retry && !path.startsWith("/auth/")) {
    if (await refreshSession()) return request<T>(path, init, false);
    accessToken = null;
    onSessionLost();
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new ApiError(res.status, messageFrom(body.detail));
  }
  return res.json() as Promise<T>;
}

const send = (method: string) => <T>(path: string, body?: unknown) =>
  request<T>(path, { method, body: body === undefined ? undefined : JSON.stringify(body) });

export const http = {
  get: <T>(path: string) => request<T>(path),
  post: send("POST"),
  patch: send("PATCH"),
  del: <T>(path: string) => request<T>(path, { method: "DELETE" }),
  upload: <T>(path: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<T>(path, { method: "POST", body: form });
  },
};

export async function login(email: string, password: string): Promise<void> {
  const res = await http.post<{ access_token: string }>("/auth/login", { email, password });
  accessToken = res.access_token;
}

export async function logout(): Promise<void> {
  await http.post("/auth/logout").catch(() => {});
  accessToken = null;
}
