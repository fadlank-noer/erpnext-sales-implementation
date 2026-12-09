"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { apiGet, apiPost } from "@/lib/client";
import PayButton from "@/components/PayButton";
import CheckPaymentButton from "@/components/CheckPaymentButton";
import SignaturePad, { SignaturePadHandle } from "@/components/SignaturePad";

const idr = (n: number) => "Rp" + Math.round(n || 0).toLocaleString("id-ID");

type AgreementResponse = {
  sign_status: string;
  can_sign: boolean;
  signed: boolean;
  signature: string;
  signed_at: string;
  signer_name: string | null;
  token_expiry: string;
  document_text: string;
  payment: { paid: boolean; can_pay: boolean; gross_amount: number };
  order: {
    id: string;
    opportunity: string | null;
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
  const [hasInk, setHasInk] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [paymentDone, setPaymentDone] = useState(false);
  const padRef = useRef<SignaturePadHandle>(null);

  const load = useCallback(async () => {
    try {
      const res = await apiGet<AgreementResponse>(
        `ilife_orders.ilife.api.public.agreement_by_token?token=${encodeURIComponent(token)}`
      );
      setData(res);
      setSignerName((prev) => prev || res.signer_name || res.order.customer_name);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, [token]);

  useEffect(() => {
    load();
  }, [load]);

  const submitSign = async () => {
    const signature = padRef.current?.getDataUrl() ?? null;
    if (!signerName.trim()) {
      setError("Nama penandatangan wajib diisi.");
      return;
    }
    if (!signature) {
      setError("Silakan gambar tanda tangan Anda terlebih dahulu.");
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      await apiPost("ilife_orders.ilife.api.public.sign_agreement", {
        token,
        signer_name: signerName.trim(),
        signature_image: signature,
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
  const orderRef = o.opportunity || o.id;
  const statusHref = `/status?order=${encodeURIComponent(orderRef)}&email=${encodeURIComponent(o.email)}`;
  const signed = data.signed;
  const needsPayment = signed && data.payment.can_pay && !paymentDone;
  const isPaid = data.payment.paid || paymentDone;

  return (
    <main className="container" style={{ maxWidth: 760 }}>
      <h1 className="page-title">Tanda Tangan Elektronik</h1>
      <p className="page-subtitle">
        Review perjanjian di bawah, gambar tanda tangan Anda, lalu lanjutkan ke
        pembayaran bon pre-payment.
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
              <span
                className={`badge ${
                  isPaid ? "ok" : signed ? "info" : "warn"
                }`}
              >
                {isPaid ? "Lunas" : signed ? "Ditandatangani" : "Menunggu Tanda Tangan"}
              </span>
            </div>
            {data.token_expiry && data.token_expiry !== "None" && (
              <div className="muted" style={{ marginTop: 6 }}>
                Token berlaku s/d{" "}
                {new Date(data.token_expiry).toLocaleString("id-ID")}
              </div>
            )}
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

        {data.can_sign && (
          <div className="section-gap">
            <label className="field full">
              Nama Penandatangan
              <input
                value={signerName}
                onChange={(e) => setSignerName(e.target.value)}
                placeholder="Nama lengkap sesuai identitas"
              />
            </label>

            <div style={{ marginTop: 14 }}>
              <div className="row-between">
                <b style={{ fontSize: 14 }}>Tanda tangan di sini:</b>
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => padRef.current?.clear()}
                >
                  Bersihkan
                </button>
              </div>
              <SignaturePad
                ref={padRef}
                onChange={setHasInk}
                height={190}
                disabled={submitting}
              />
              <p className="muted" style={{ marginTop: 6 }}>
                Gambar menggunakan mouse, jari, atau stylus. Tanda tangan ini
                tersimpan sebagai electronic signature pada dokumen ERPNext.
              </p>
            </div>

            {error && <p className="alert err section-gap">{error}</p>}

            <div className="section-gap">
              <button
                className="btn"
                onClick={submitSign}
                disabled={submitting || !hasInk || !signerName.trim()}
              >
                {submitting ? "Menyimpan..." : "Tanda Tangani Perjanjian"}
              </button>
            </div>
          </div>
        )}

        {signed && !data.can_sign && (
          <div className="section-gap">
            <div className="alert ok">
              Dokumen sudah ditandatangani
              {data.signer_name ? ` oleh ${data.signer_name}` : ""}
              {data.signed_at
                ? ` pada ${new Date(data.signed_at).toLocaleString("id-ID")}`
                : ""}
              .
            </div>
            {data.signature && (
              <div className="sig-preview">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={data.signature} alt="Tanda tangan customer" />
              </div>
            )}
          </div>
        )}

        {needsPayment && (
          <div className="section-gap">
            <div className="alert info">
              Perjanjian sudah ditandatangani. Silakan lakukan pembayaran bon
              pre-payment sebesar <b>{idr(o.payment_due_now)}</b>.
            </div>
            <div className="section-gap">
              <PayButton
                orderId={orderRef}
                email={o.email}
                onPaid={() => setPaymentDone(true)}
              />
              <div style={{ marginTop: 10 }}>
                <CheckPaymentButton
                  orderId={orderRef}
                  email={o.email}
                  onResult={(r) => {
                    if (r.paid) setPaymentDone(true);
                    else load();
                  }}
                  label="Sudah bayar? Cek Status"
                />
              </div>
            </div>
          </div>
        )}

        {signed && isPaid && (
          <div className="alert ok section-gap">
            Pembayaran diterima! Pesanan Anda sedang diproses untuk pengiriman.{" "}
            <Link href={statusHref}>Lihat status pesanan →</Link>
          </div>
        )}

        {signed && !needsPayment && !isPaid && (
          <div className="alert info section-gap">
            Menunggu verifikasi pembayaran.{" "}
            <Link href={statusHref}>Lihat status pesanan →</Link>
          </div>
        )}
      </div>
    </main>
  );
}
