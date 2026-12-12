const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:5000/api/v1").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(message: string, public code: string, public status: number, public details: Record<string, unknown> = {}) { super(message); this.name = "ApiError"; }
}

type ApiOptions = Omit<RequestInit, "body"> & { body?: unknown; formData?: FormData };

function cookie(name: string) { if (typeof document === "undefined") return ""; const entry = document.cookie.split("; ").find((item) => item.startsWith(`${name}=`)); return entry ? decodeURIComponent(entry.split("=").slice(1).join("=")) : ""; }

export async function api<T>(path: string, options: ApiOptions = {}): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers = new Headers(options.headers);
  const csrf = cookie("csrf_access_token");
  if (!["GET", "HEAD", "OPTIONS"].includes(method) && csrf) headers.set("X-CSRF-TOKEN", csrf);
  if (options.body !== undefined) headers.set("Content-Type", "application/json");
  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    method,
    headers,
    credentials: "include",
    body: options.formData ?? (options.body !== undefined ? JSON.stringify(options.body) : undefined),
  });
  const text = await response.text();
  let payload: { data?: T; error?: { code?: string; message?: string; details?: Record<string, unknown> } } = {};
  if (text) { try { payload = JSON.parse(text); } catch { if (!response.ok) throw new ApiError("Le serveur a renvoyé une réponse non JSON.", "INVALID_RESPONSE", response.status); throw new ApiError("Réponse API invalide.", "INVALID_RESPONSE", response.status); } }
  if (!response.ok) {
    if (response.status === 401 && typeof window !== "undefined" && !path.startsWith("/auth/")) window.dispatchEvent(new Event("social-publisher:unauthorized"));
    throw new ApiError(payload.error?.message ?? `Erreur HTTP ${response.status}`, payload.error?.code ?? "HTTP_ERROR", response.status, payload.error?.details ?? {});
  }
  return payload.data as T;
}

export function mediaUrl(path: string | null) { if (!path) return ""; return `${API_URL.replace(/\/api\/v1$/, "")}${path}`; }
export { API_URL };
