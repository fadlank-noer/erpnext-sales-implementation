"use client";

/** Helper fetch dari browser ke Frappe (guest endpoints, CORS diizinkan). */

export const API_URL =
  process.env.NEXT_PUBLIC_FRAPPE_URL ?? "http://127.0.0.1:8006";

export async function apiGet<T>(method: string): Promise<T> {
  const res = await fetch(`${API_URL}/api/method/${method}`);
  const json = await res.json().catch(() => null);
  if (!res.ok) throw new Error(extractError(json) ?? `HTTP ${res.status}`);
  return (json.message ?? json) as T;
}

export async function apiPost<T>(
  method: string,
  body: Record<string, unknown>
): Promise<T> {
  const res = await fetch(`${API_URL}/api/method/${method}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const json = await res.json().catch(() => null);
  if (!res.ok) throw new Error(extractError(json) ?? `HTTP ${res.status}`);
  return (json.message ?? json) as T;
}

function extractError(json: unknown): string | null {
  if (!json || typeof json !== "object") return null;
  const obj = json as Record<string, unknown>;
  if (typeof obj.message === "string") return obj.message;
  if (Array.isArray(obj._server_messages)) {
    try {
      const msgs = (obj._server_messages as string[]).map((m) =>
        JSON.parse(m)
      ) as Array<{ message?: string }>;
      return msgs.map((m) => m.message).join("; ") || null;
    } catch {
      return null;
    }
  }
  return null;
}
