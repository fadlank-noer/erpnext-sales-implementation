/** Server-side helper untuk memanggil API Frappe (whitelisted guest methods). */

export const FRAPPE_URL = process.env.FRAPPE_URL ?? "http://127.0.0.1:8006";
export const PUBLIC_FRAPPE_URL =
  process.env.NEXT_PUBLIC_FRAPPE_URL ?? FRAPPE_URL;

export async function frappeGet<T>(method: string): Promise<T> {
  const res = await fetch(`${FRAPPE_URL}/api/method/${method}`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`Frappe ${method} -> HTTP ${res.status}`);
  const json = await res.json();
  return (json.message ?? json) as T;
}

export async function frappePost<T>(
  method: string,
  body: Record<string, unknown>
): Promise<T> {
  const res = await fetch(`${FRAPPE_URL}/api/method/${method}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const json = await res.json().catch(() => null);
  if (!res.ok) {
    const message = json?.message ?? json?._server_messages ?? res.statusText;
    throw new Error(
      typeof message === "string" ? message : JSON.stringify(message)
    );
  }
  return (json.message ?? json) as T;
}
