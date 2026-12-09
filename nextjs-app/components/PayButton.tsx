"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { apiPost } from "@/lib/client";

declare global {
  interface Window {
    snap?: {
      pay: (
        token: string,
        opts?: Record<string, (result: unknown) => void>
      ) => void;
    };
  }
}

type PaymentConfig = { clientKey: string; snapUrl: string };

// fallback build-time (kalau route runtime tidak tersedia)
const FALLBACK_SNAP_URL =
  process.env.NEXT_PUBLIC_MIDTRANS_SNAP_URL ??
  "https://app.sandbox.midtrans.com/snap/snap.js";
const FALLBACK_CLIENT_KEY = process.env.NEXT_PUBLIC_MIDTRANS_CLIENT_KEY ?? "";

async function fetchPaymentConfig(): Promise<PaymentConfig> {
  try {
    const res = await fetch("/api/payment-config", { cache: "no-store" });
    if (res.ok) {
      const json = (await res.json()) as Partial<PaymentConfig>;
      if (json.snapUrl) {
        return {
          clientKey: json.clientKey ?? "",
          snapUrl: json.snapUrl,
        };
      }
    }
  } catch {
    /* pakai fallback */
  }
  return { clientKey: FALLBACK_CLIENT_KEY, snapUrl: FALLBACK_SNAP_URL };
}

/**
 * Prefix client key TIDAK bisa dipakai untuk menebak environment: dashboard
 * Midtrans baru menerbitkan client key sandbox tanpa prefix "SB-Mid-client-".
 * Jadi hanya nilai kosong yang bisa dipastikan salah dari sisi klien.
 */
function configProblem(config: PaymentConfig | null): string | null {
  if (!config) return null;
  if (!config.clientKey) {
    return "Midtrans client key belum diset di server (NEXT_PUBLIC_MIDTRANS_CLIENT_KEY).";
  }
  return null;
}

function loadSnapScript(config: PaymentConfig): Promise<void> {
  return new Promise((resolve, reject) => {
    if (window.snap) return resolve();
    const existing = document.querySelector<HTMLScriptElement>(
      'script[data-ilife-snap="1"]'
    );
    if (existing) {
      existing.addEventListener("load", () => resolve());
      existing.addEventListener("error", () =>
        reject(new Error("Gagal memuat Midtrans Snap"))
      );
      return;
    }
    if (!config.snapUrl) {
      reject(new Error("Snap URL Midtrans belum dikonfigurasi"));
      return;
    }
    const script = document.createElement("script");
    script.src = config.snapUrl;
    script.setAttribute("data-client-key", config.clientKey);
    script.setAttribute("data-ilife-snap", "1");
    script.onload = () => resolve();
    script.onerror = () => reject(new Error("Gagal memuat Midtrans Snap"));
    document.body.appendChild(script);
  });
}

export default function PayButton({
  orderId,
  email,
  onPaid,
}: {
  orderId: string;
  email: string;
  onPaid?: () => void;
}) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [config, setConfig] = useState<PaymentConfig | null>(null);
  const configRef = useRef<PaymentConfig | null>(null);

  useEffect(() => {
    let alive = true;
    fetchPaymentConfig().then((cfg) => {
      if (!alive) return;
      configRef.current = cfg;
      setConfig(cfg);
    });
    return () => {
      alive = false;
    };
  }, []);

  const pay = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const result = await apiPost<{
        snap_token: string;
        redirect_url?: string;
        mock: boolean;
        amount_display?: string;
      }>("ilife_orders.ilife.api.public.create_snap_token", {
        order_id: orderId,
        email,
      });

      // MOCK mode: server key Midtrans belum dikonfigurasi -> settlement simulasi.
      if (result.mock) {
        await apiPost("ilife_orders.ilife.api.public.simulate_payment", {
          order_id: orderId,
          email,
        });
        onPaid?.();
        setLoading(false);
        return;
      }

      const cfg = configRef.current ?? (await fetchPaymentConfig());
      configRef.current = cfg;
      setConfig(cfg);

      try {
        await loadSnapScript(cfg);
      } catch (e) {
        // snap.js diblokir / client key salah -> fallback halaman pembayaran Midtrans.
        if (result.redirect_url) {
          window.location.href = result.redirect_url;
          return;
        }
        throw e;
      }

      if (!window.snap) {
        throw new Error(
          "Midtrans Snap tidak tersedia. Periksa client key / koneksi internet."
        );
      }

      window.snap.pay(result.snap_token, {
        onSuccess: async () => {
          try {
            await apiPost("ilife_orders.ilife.api.public.confirm_payment", {
              order_id: orderId,
              email,
            });
          } finally {
            setLoading(false);
            onPaid?.();
          }
        },
        onPending: () => {
          setLoading(false);
          onPaid?.();
        },
        onError: () => {
          setError(
            "Pembayaran gagal di Midtrans. Silakan coba lagi atau gunakan metode lain."
          );
          setLoading(false);
        },
        onClose: () => {
          setLoading(false);
        },
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setLoading(false);
    }
  }, [orderId, email, onPaid]);

  const problem = configProblem(config);

  return (
    <div>
      <button className="btn" onClick={pay} disabled={loading}>
        {loading ? "Memproses..." : "Bayar Sekarang"}
      </button>
      {problem && (
        <p className="alert err" style={{ marginTop: 10 }}>
          {problem}
        </p>
      )}
      {error && (
        <p className="alert err" style={{ marginTop: 10 }}>
          {error}
        </p>
      )}
    </div>
  );
}
