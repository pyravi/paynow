export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public code: string,
  ) {
    super(message);
  }
}

type Options = { method?: string; body?: unknown };

/** All calls go through the same-origin /api/v1 proxy. The session is an httpOnly cookie. */
export async function api<T>(path: string, { method = "GET", body }: Options = {}): Promise<T> {
  const isFormData = typeof FormData !== "undefined" && body instanceof FormData;
  const res = await fetch(`/api/v1${path}`, {
    method,
    credentials: "same-origin",
    headers: {
      ...(isFormData ? {} : { "Content-Type": "application/json" }),
      "X-Requested-With": "bbps-web", // required by the backend for cookie-authenticated writes
    },
    body: body === undefined ? undefined : isFormData ? body : JSON.stringify(body),
  });
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const validation = Array.isArray(data?.detail)
      ? data.detail.map((d: { msg: string }) => d.msg).join("; ")
      : undefined;
    throw new ApiError(data?.error?.message ?? validation ?? "Request failed", res.status, data?.error?.code ?? "error");
  }
  return data as T;
}

export function qs(params: Record<string, string | number | undefined | null>) {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") sp.set(k, String(v));
  const s = sp.toString();
  return s ? `?${s}` : "";
}
