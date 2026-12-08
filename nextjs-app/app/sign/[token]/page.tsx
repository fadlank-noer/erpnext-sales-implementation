"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { apiGet, apiPost } from "@/lib/client";
import PayButton from "@/components/PayButton";

const idr = (n: number) => "Rp" + Math.round(n || 0).toLocaleString("id-ID");

type AgreementResponse = {
  sign_status: string;
  token_expiry: string;
  document_text: string;
  signer_name: string;
  order: {
    id: string;
    status: string;
    customer_name: string;
    email: string;
    purchase_type: string;
    tenure_years: string;
    down_payment: number;
    monthly_amount: number;
    total_amount: number;
    payment_due_now: number;
    include_subscription: boolean;
    subscription_amount: number;
  };
};

export default function SignPage() {
  const { token } = useParams<{ token: string }>();
  const [data, setData] = useState<AgreementResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [signerName, setSignerName] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [paymentDone, setPaymentDone] = useState(false);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const drawing = useRef(false);

  const load = useCallback(async () => {
    try {
      const res = await apiGet<AgreementResponse>(
        `ilife_orders.ilife.api.public.agreement_by_token?token=${token}`
      );
      setData(res);
      if (!res.signer_name) setSignerName(res.order.customer_name);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, [token]);

  useEffect(() => {
    load();
  }, [load]);

  // --- signature canvas (pointer events) ---
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    canvas.width = canvas.offsetWidth * 2;
    canvas.height = canvas.height * 2;
    ctx.scale(2, 2);
    ctx.lineWidth = 2.4;
    ctx.lineCap = "round";
    ctx.strokeStyle = "#0b5680";

    const pos = (e: PointerEvent) => {
      const rect = canvas.getBoundingClientRect();
      return { x: e.clientX - rect.left, y: e.clientY - rect.top };
    };
    const down = (e: PointerEvent) => {
      drawing.current = true;
      const p = pos(e);
      ctx.beginPath();
      ctx.moveTo(p.x, p.y);
      canvas.setPointerCapture(e.pointerId);
    };
    const move = (e: PointerEvent) => {
      if (!drawing.current) return;
      const p = pos(e);
      ctx.lineTo(p.x, p.y);
      ctx.stroke();
    };
    const up = () => {
      drawing.current = false;
    };
    canvas.addEventListener("pointerdown", down);
    canvas.addEventListener("pointermove", move);
    canvas.addEventListener("pointerup", up);
    canvas.addEventListener("pointerleave", up);
    return () => {
      canvas.removeEventListener("pointerdown", down);
      canvas.removeEventListener("pointermove", move);
      canvas.removeEventListener("pointerup", up);
      canvas.removeEventListener("pointerleave", up);
    };
  }, [data?.sign_status]);

  const clearCanvas = () => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (canvas && ctx)
      ctx.clearRect(0, 0, canvas.width, canvas.height);
  };

  const submitSign = async () => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    if (!signerName.trim()) {
      setError("Nama penandatangan wajib diisi.");
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      await apiPost("ilife_orders.ilife.api.public.sign_agreement", {
        token,
        signer_name: signerName,
        signature_image: canvas.toDataURL("image/png"),
      });
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSubmitting(false);
    }
  };

  if (error && !data)
    return (
      <main className="container">
        <div className="alert err">{error}</div>
      </main>
    );
  if (!data)
    return (
      <main className="container">
        <p className="muted">Memuat dokumen...</p>
      </main>
    );

  const o = data.order;
  const signable = data.sign_status === "Sent" && o.status === "Lead";
  const awaitingPayment =
    data.sign_status === "Signed" &&
    (o.status === "Signed" || o.status === "Payment Pending");

  return (
    <main className="container" style={{ maxWidth: 760 }}>
      <h1 className="page-title">Tanda Tangan Elektronik</h1>
      <p className="page-subtitle">
        Review perjanjian di bawah, lalu tanda tangani untuk melanjutkan ke
        pembayaran.
      </p>

      <div className="card">
        <div className="row-between">
          <div>
            <div className="product-code">{o.id}</div>
            <h3 className="product-name" style={{ marginTop: 8 }}>
              {o.customer_name}
            </h3>
          </div>
          <div style={{ textAlign: "right" }}>
            <div>
              <span className={`badge ${o.status === "Lead" ? "warn" : o.status === "Signed" ? "info" : "ok"}`}>
                {o.status}
              </span>
            </div>
            <div className="muted" style={{ marginTop: 6 }}>
              Token berlaku s/d {new Date(data.token_expiry).toLocaleString("id-ID")}
            </div>
          </div>
        </div>

        <div className="section-gap">
          <table className="data-table">
            <tbody>
              <tr>
                <td>Skema</td>
                <td>
                  <b>{o.purchase_type}</b>
                  {o.purchase_type === "Cicilan" && ` ${o.tenure_years} tahun`}
                </td>
              </tr>
              {o.purchase_type === "Cicilan" && (
                <>
                  <tr>
                    <td>Down Payment</td>
                    <td>{idr(o.down_payment)}</td>
                  </tr>
                  <tr>
                    <td>Cicilan Bulanan</td>
                    <td>
                      {idr(o.monthly_amount)} x {Number(o.tenure_years) * 12} bulan
                    </td>
                  </tr>
                </>
              )}
              <tr>
                <td>Total Kontrak</td>
                <td>{idr(o.total_amount)}</td>
              </tr>
              <tr>
                <td>Dibayar sekarang (bon pre-payment)</td>
                <td>
                  <b>{idr(o.payment_due_now)}</b>
                </td>
              </tr>
              {o.include_subscription && (
                <tr>
                  <td>Subscription on-demand filter &amp; servis</td>
                  <td>{idr(o.subscription_amount)}/tahun</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="section-gap doc-text">{data.document_text}</div>

        {signable && (
          <div className="section-gap">
            <label className="field full">
              Nama Penandatangan
              <input
                value={signerName}
                onChange={(e) => setSignerName(e.target.value)}
              />
            </label>
            <div style={{ marginTop: 10 }}>
              <div className="row-between">
                <b style={{ fontSize: 14 }}>Tanda tangan di sini:</b>
                <button className="btn btn-ghost" onClick={clearCanvas}>
                  Bersihkan
                </button>
              </div>
              <canvas className="sig-canvas" ref={canvasRef} />
            </div>
            {error && <p className="alert err section-gap">{error}</p>}
            <div className="section-gap">
              <button
                className="btn"
                onClick={submitSign}
                disabled={submitting}
              >
                {submitting ? "Menyimpan..." : "Tanda Tangani Perjanjian"}
              </button>
            </div>
          </div>
        )}

        {data.sign_status === "Signed" && !awaitingPayment && (
          <div className="alert ok section-gap">
            Dokumen sudah ditandatangani oleh {data.signer_name}.{" "}
            <Link href={`/status?order=${o.id}&email=${encodeURIComponent(o.email)}`}>
              Lihat status pesanan →
            </Link>
          </div>
        )}

        {awaitingPayment && (
          <div className="section-gap">
            {!paymentDone ? (
              <>
                <div className="alert info">
                  Perjanjian sudah ditandatangani. Silakan lakukan pembayaran
                  bon pre-payment sebesar <b>{idr(o.payment_due_now)}</b>.
                </div>
                <div className="section-gap">
                  <PayButton
                    orderId={o.id}
                    email={o.email}
                    onPaid={() => setPaymentDone(true)}
                  />
                </div>
              </>
            ) : (
              <div className="alert ok">
                Pembayaran diterima! Pesanan Anda sedang diproses untuk
                pengiriman.{" "}
                <Link
                  href={`/status?order=${o.id}&email=${encodeURIComponent(o.email)}`}
                >
                  Lihat status pesanan →
                </Link>
              </div>
            )}
          </div>
        )}

        {error && signable && <p className="alert err section-gap">{error}</p>}
      </div>
    </main>
  );
}
