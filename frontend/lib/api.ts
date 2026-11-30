export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

let workspace = "";
let refreshing: Promise<Response> | undefined;

export function setWorkspace(id: string) {
  workspace = id;
}

export async function apiResponse(path: string, options: RequestInit = {}, retry = true): Promise<Response> {
  const headers = new Headers(options.headers);
  headers.set("x-scout-request", "1");
  if (workspace) headers.set("x-scout-workspace", workspace);
  if (typeof options.body === "string") headers.set("content-type", "application/json");
  const response = await fetch(`/api${path}`, { ...options, headers, cache: "no-store" });
  if (response.status === 401 && !path.startsWith("/auth/") && retry) {
    refreshing ??= fetch("/api/auth/refresh", { method: "POST", headers: { "x-scout-request": "1" } })
      .finally(() => { refreshing = undefined; });
    if ((await refreshing).ok) return apiResponse(path, options, false);
    if (path !== "/me") window.dispatchEvent(new Event("scout-session-expired"));
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body?.detail;
    throw new ApiError(response.status, typeof detail === "string" ? detail :
      Array.isArray(detail) ? detail.map((item) => item.msg).join(". ") : "Scout could not complete the request.");
  }
  return response;
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await apiResponse(path, options);
  return response.status === 204 ? undefined as T : await response.json() as T;
}

export function write<T = unknown>(path: string, payload?: unknown, method = "POST") {
  return api<T>(path, { method, body: payload instanceof FormData ? payload : JSON.stringify(payload ?? {}) });
}

export function downloadFile(content: Blob | string, filename: string) {
  const url = typeof content === "string" ? content : URL.createObjectURL(content);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.rel = "noopener";
  link.click();
  if (typeof content !== "string") setTimeout(() => URL.revokeObjectURL(url), 1000);
}
