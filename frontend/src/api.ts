const USER_KEY = "vx_user_id";

export const getUserId = (): number | null => {
  const v = localStorage.getItem(USER_KEY);
  return v ? Number(v) : null;
};
export const setUserId = (id: number) => localStorage.setItem(USER_KEY, String(id));

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

function messageFrom(body: unknown, fallback: string): string {
  const detail = (body as { detail?: unknown })?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((d) => d?.msg ?? "Invalid input").join("; ");
  if (detail && typeof detail === "object" && "message" in detail) {
    const d = detail as { message: string; missing_fields?: string[] };
    return d.missing_fields?.length ? `${d.message}: missing ${d.missing_fields.join(", ")}` : d.message;
  }
  return fallback;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  const uid = getUserId();
  if (uid) headers["X-User-Id"] = String(uid);
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(`/api${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new ApiError("Cannot reach the server. Is the backend running on port 8000?", 0);
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(messageFrom(data, `Request failed (${res.status})`), res.status);
  return data as T;
}

export const api = {
  get: <T,>(p: string) => request<T>("GET", p),
  post: <T,>(p: string, b?: unknown) => request<T>("POST", p, b ?? {}),
  put: <T,>(p: string, b: unknown) => request<T>("PUT", p, b),
  patch: <T,>(p: string, b: unknown) => request<T>("PATCH", p, b),
  del: <T = void,>(p: string) => request<T>("DELETE", p),
};

/** Multipart upload with progress (fetch cannot report upload progress). */
export function upload<T>(path: string, form: FormData, onProgress?: (pct: number) => void): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/api${path}`);
    const uid = getUserId();
    if (uid) xhr.setRequestHeader("X-User-Id", String(uid));
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress?.(Math.round((e.loaded / e.total) * 100));
    xhr.onerror = () => reject(new ApiError("Cannot reach the server. Is the backend running on port 8000?", 0));
    xhr.onload = () => {
      let data: unknown = null;
      try {
        data = JSON.parse(xhr.responseText);
      } catch {
        /* non-JSON error body */
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data as T);
      else reject(new ApiError(messageFrom(data, `Upload failed (${xhr.status})`), xhr.status));
    };
    xhr.send(form);
  });
}
