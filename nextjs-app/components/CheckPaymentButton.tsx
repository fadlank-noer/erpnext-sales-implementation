"use client";

import { useState } from "react";
import { apiPost } from "@/lib/client";

export type PaymentCheckResult = {
  order_id?: string;
  sales_order?: string;
  paid: boolean;
  payment_status?: string | null;
  transaction_status?: string | null;
  message?: string | null;
  mock?: boolean;
  subscription?: unknown;
};

/**
 * Tombol "Cek Status Pembayaran" — memicu pengecekan ke Midtrans Status API
 * dari sisi server (pengganti webhook saat dev/lokal), lalu mencatat Payment
 * Entry bila transaksi sudah settlement.
 */
export default function CheckPaymentButton({
  orderId,
  email,
  onResult,
  label = "Cek Status Pembayaran",
}: {
  orderId: string;
  email: string;
  onResult?: (result: PaymentCheckResult) => void;
  label?: string;
}) {
  const [loading, setLoading] = useState(false);
  const [info, setInfo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const check = async () => {
    setLoading(true);
    setError(null);
    setInfo(null);
    try {
      const result = await apiPost<PaymentCheckResult>(
        "ilife_orders.ilife.api.public.check_payment_status",
        { order_id: orderId, email }
      );
      if (result.paid) {
        setInfo(
          `Pembayaran diterima (${result.payment_status || result.transaction_status || "Settlement"}).`
        );
      } else {
        setInfo(
          result.message ||
            `Status Midtrans: ${result.transaction_status || "-"} / ${result.payment_status || "-"}`
        );
      }
      onResult?.(result);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <button
        type="button"
        className="btn btn-outline"
        onClick={check}
        disabled={loading}
      >
        {loading ? "Mengecek..." : label}
      </button>
      {info && (
        <p className="alert info" style={{ marginTop: 10 }}>
          {info}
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
