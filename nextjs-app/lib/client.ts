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
  // Frappe mengirim ValidationError (HTTP 417) lewat _server_messages.
  // Ambil pesan aslinya supaya customer melihat penyebab, bukan sekadar "417".
  if (Array.isArray(obj._server_messages)) {
    try {
      const msgs = (obj._server_messages as string[]).map((m) =>
        JSON.parse(m)
      ) as Array<{ message?: string }>;
      const text = msgs
        .map((m) => m.message)
        .filter(Boolean)
        .join("; ");
      if (text) return text;
    } catch {
      /* fallthrough */
    }
  }
  if (typeof obj._error_message === "string") return obj._error_message;
  if (typeof obj.message === "string") return obj.message;
  if (typeof obj.exception === "string") {
    // "frappe.exceptions.ValidationError: pesan" -> tampilkan pesannya saja
    const parts = obj.exception.split(":");
    return parts.length > 1 ? parts.slice(1).join(":").trim() : obj.exception;
  }
  return null;
}
