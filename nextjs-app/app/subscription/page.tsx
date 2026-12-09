"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { apiPost } from "@/lib/client";
import MembershipCard, {
  SubscriptionInfo,
} from "@/components/MembershipCard";

type SubscriptionResponse = {
  order: {
    id: string;
    email: string;
    customer_name: string;
    status: string;
    sales_order: string | null;
  };
  subscription: SubscriptionInfo | null;
};

function SubscriptionView() {
  const params = useSearchParams();
  const [orderId, setOrderId] = useState(params.get("order") ?? "");
  const [email, setEmail] = useState(params.get("email") ?? "");
  const [data, setData] = useState<SubscriptionResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async (id = orderId, mail = email) => {
    if (!id || !mail) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiPost<SubscriptionResponse>(
        "ilife_orders.ilife.api.public.order_status",
        { order_id: id, email: mail }
      );
      setData(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setData(null);
    } finally {
      setLoading(false);
    }
  }, [orderId, email]);

  useEffect(() => {
    if (params.get("order") && params.get("email")) {
      load(params.get("order")!, params.get("email")!);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div>
      <h1 className="page-title">Membership Saya</h1>
      <p className="page-subtitle">
        Masukkan nomor pesanan dan email untuk melihat status langganan servis
        filter Anda.
      </p>

      <div className="card">
        <div className="form-grid">
          <label className="field">
            Nomor Pesanan
            <input
              placeholder="CRM-OPP-2026-00008"
              value={orderId}
              onChange={(e) => setOrderId(e.target.value)}
              autoComplete="off"
            />
          </label>
          <label className="field">
            Email
            <input
              type="email"
              placeholder="email@anda.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
        </div>
        <div style={{ marginTop: 14 }}>
          <button
            className="btn"
            onClick={() => load()}
            disabled={loading || !orderId || !email}
          >
            {loading ? "Mencari..." : "Lihat Membership"}
          </button>
        </div>
        {error && <p className="alert err section-gap">{error}</p>}
      </div>

      {data && (
        <div className="section-gap">
          {data.subscription ? (
            <>
              <MembershipCard subscription={data.subscription} />
              <p className="muted" style={{ marginTop: 10 }}>
                Membership tercatat otomatis setelah pembayaran diterima.{" "}
                <Link
                  href={`/status?order=${encodeURIComponent(
                    data.order.id
                  )}&email=${encodeURIComponent(data.order.email)}`}
                >
                  Lihat status pesanan →
                </Link>
              </p>
            </>
          ) : (
            <div className="card">
              <div className="alert info">
                Belum ada membership aktif untuk pesanan{" "}
                <b>{data.order.id}</b>.
              </div>
              <p className="muted" style={{ marginTop: 10 }}>
                Membership aktif setelah perjanjian ditandatangani dan pembayaran
                diterima (status <b>Lunas</b>). Cek{" "}
                <Link
                  href={`/status?order=${encodeURIComponent(
                    data.order.id
                  )}&email=${encodeURIComponent(data.order.email)}`}
                >
                  status pesanan
                </Link>{" "}
                untuk melihat progres pembayaran.
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function SubscriptionPage() {
  return (
    <main className="container" style={{ maxWidth: 820 }}>
      <Suspense fallback={<p className="muted">Memuat...</p>}>
        <SubscriptionView />
      </Suspense>
    </main>
  );
}
