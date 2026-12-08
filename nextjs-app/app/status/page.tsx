"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { apiPost } from "@/lib/client";
import PayButton from "@/components/PayButton";

const idr = (n: number) => "Rp" + Math.round(n || 0).toLocaleString("id-ID");

type Installment = {
  installment_no: number;
  due_date: string;
  amount: number;
  status: string;
  paid_date: string | null;
};
type Subscription = {
  name: string;
  service_type: string;
  start_date: string;
  end_date: string;
  annual_price: number;
  status: string;
};
type StatusResponse = {
  order: {
    id: string;
    status: string;
    customer_name: string;
    email: string;
    product_name: string;
    product_code: string;
    purchase_type: string;
    tenure_years: string;
    down_payment: number;
    monthly_amount: number;
    total_amount: number;
    payment_due_now: number;
    include_subscription: boolean;
    subscription_amount: number;
    payment_status: string;
    sales_order: string | null;
    delivery_note: string | null;
    sync_status: string;
  };
  timeline: Array<{ status: string; reached: boolean; current: boolean }>;
  installments: Installment[];
  subscription: Subscription | null;
  payment: {
    can_pay: boolean;
    has_snap_token: boolean;
    mock_mode: boolean;
    payment_status: string;
  };
};

function StatusView() {
  const params = useSearchParams();
  const [orderId, setOrderId] = useState(params.get("order") ?? "");
  const [email, setEmail] = useState(params.get("email") ?? "");
  const [data, setData] = useState<StatusResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const fetchStatus = useCallback(
    async (id = orderId, mail = email) => {
      if (!id || !mail) return;
      setLoading(true);
      setError(null);
      try {
        const res = await apiPost<StatusResponse>(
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
    },
    [orderId, email]
  );

  useEffect(() => {
    if (params.get("order") && params.get("email")) {
      fetchStatus(params.get("order")!, params.get("email")!);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div>
      <h1 className="page-title">Cek Status Pesanan</h1>
      <p className="page-subtitle">
        Masukkan nomor pesanan dan email yang Anda gunakan saat memesan.
      </p>

      <div className="card">
        <div className="form-grid">
          <label className="field">
            Nomor Pesanan
            <input
              placeholder="ILF-ORD-..."
              value={orderId}
              onChange={(e) => setOrderId(e.target.value)}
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
            onClick={() => fetchStatus()}
            disabled={loading || !orderId || !email}
          >
            {loading ? "Mencari..." : "Cek Status"}
          </button>
        </div>
        {error && <p className="alert err section-gap">{error}</p>}
      </div>

      {data && (
        <div className="card section-gap">
          <div className="row-between">
            <div>
              <span className="product-code">{data.order.id}</span>
              <h3 className="product-name" style={{ marginTop: 8 }}>
                {data.order.product_name} ({data.order.product_code})
              </h3>
              <p className="muted">
                {data.order.customer_name} — {data.order.purchase_type}
                {data.order.purchase_type === "Cicilan" &&
                  ` ${data.order.tenure_years} tahun`}
                {" · "}
                Total kontrak {idr(data.order.total_amount)}
              </p>
            </div>
            <div>
              <span
                className={`badge ${
                  data.order.status === "Done"
                    ? "ok"
                    : data.order.status === "Cancelled"
                      ? "err"
                      : "info"
                }`}
              >
                {data.order.status}
              </span>
              {data.order.payment_status && (
                <div className="muted" style={{ marginTop: 6 }}>
                  Pembayaran: {data.order.payment_status}
                </div>
              )}
            </div>
          </div>

          <div className="timeline">
            {data.timeline.map((t) => (
              <span
                key={t.status}
                className={`step ${t.current ? "current" : t.reached ? "reached" : ""}`}
              >
                {t.status}
              </span>
            ))}
          </div>

          {data.payment.can_pay && (
            <div className="alert info section-gap">
              Perjanjian sudah ditandatangani — bon pre-payment{" "}
              <b>{idr(data.order.payment_due_now)}</b> menunggu pembayaran.
              <div className="section-gap">
                <PayButton
                  orderId={data.order.id}
                  email={data.order.email}
                  onPaid={() => fetchStatus()}
                />
              </div>
            </div>
          )}

          {data.order.sales_order && (
            <p className="muted section-gap">
              ERPNext: Sales Order <b>{data.order.sales_order}</b>
              {data.order.delivery_note && (
                <>
                  {" "}
                  · Delivery Note <b>{data.order.delivery_note}</b>
                </>
              )}
              {" · "}
              Sync: <span className="badge ok">{data.order.sync_status}</span>
            </p>
          )}

          {data.installments.length > 0 && (
            <div className="section-gap">
              <h3 style={{ margin: "0 0 8px", fontSize: 16 }}>
                Jadwal Cicilan ({data.installments.length} bulan)
              </h3>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>No</th>
                    <th>Jatuh Tempo</th>
                    <th>Jumlah</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {data.installments.map((i) => (
                    <tr key={i.installment_no}>
                      <td>{i.installment_no}</td>
                      <td>{i.due_date}</td>
                      <td>{idr(i.amount)}</td>
                      <td>
                        <span className={`badge ${i.status === "Paid" ? "ok" : "warn"}`}>
                          {i.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {data.subscription && (
            <div className="alert ok section-gap">
              <b>Subscription aktif:</b> {data.subscription.service_type} ·{" "}
              {data.subscription.start_date} s/d {data.subscription.end_date} ·{" "}
              {idr(data.subscription.annual_price)}/tahun
            </div>
          )}

          {data.order.status === "Done" && data.installments.length === 0 && (
            <div className="alert ok section-gap">
              Pesanan selesai (Beli Putus). Terima kasih!
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function StatusPage() {
  return (
    <main className="container" style={{ maxWidth: 820 }}>
      <Suspense fallback={<p className="muted">Memuat...</p>}>
        <StatusView />
      </Suspense>
    </main>
  );
}
