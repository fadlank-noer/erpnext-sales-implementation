"use client";

import { useCallback, useState } from "react";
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

const SNAP_URL = process.env.NEXT_PUBLIC_MIDTRANS_SNAP_URL ?? "";
const CLIENT_KEY = process.env.NEXT_PUBLIC_MIDTRANS_CLIENT_KEY ?? "";

function loadSnapScript(): Promise<void> {
  return new Promise((resolve, reject) => {
    if (window.snap) return resolve();
    const script = document.createElement("script");
    script.src = SNAP_URL;
    script.setAttribute("data-client-key", CLIENT_KEY);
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

  const pay = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const result = await apiPost<{
        snap_token: string;
        mock: boolean;
      }>("ilife_orders.ilife.api.public.create_snap_token", {
        order_id: orderId,
        email,
      });

      if (result.mock) {
        // Mock mode: server key Midtrans belum dikonfigurasi
        await apiPost("ilife_orders.ilife.api.public.simulate_payment", {
          order_id: orderId,
          email,
        });
        onPaid?.();
        return;
      }

      await loadSnapScript();
      window.snap?.pay(result.snap_token, {
        onSuccess: async () => {
          try {
            await apiPost("ilife_orders.ilife.api.public.confirm_payment", {
              order_id: orderId,
              email,
            });
          } finally {
            onPaid?.();
          }
        },
        onPending: () => onPaid?.(),
        onError: () => setError("Pembayaran gagal. Silakan coba lagi."),
        onClose: () => setLoading(false),
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setLoading(false);
    }
  }, [orderId, email, onPaid]);

  return (
    <div>
      <button className="btn" onClick={pay} disabled={loading}>
        {loading ? "Memproses..." : "Bayar Sekarang"}
      </button>
      {!CLIENT_KEY && (
        <p className="muted" style={{ marginTop: 8 }}>
          Mock mode: Midtrans client key belum diset — pembayaran akan
          disimulasikan server-side.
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
