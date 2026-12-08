"use client";

import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { apiGet, apiPost } from "@/lib/client";

type Plan = {
  tenure_years: string;
  down_payment: number;
  monthly_amount: number;
};
type Product = {
  code: string;
  product_name: string;
  outright_price: number;
  subscription_price: number;
  product_type?: string;
  plans: Plan[];
};

const idr = (n: number) => "Rp" + Math.round(n || 0).toLocaleString("id-ID");

function OrderForm() {
  const params = useSearchParams();
  const router = useRouter();

  const [products, setProducts] = useState<Product[]>([]);
  const [productCode, setProductCode] = useState(params.get("product") ?? "");
  const [purchaseType, setPurchaseType] = useState<"Beli Putus" | "Cicilan">(
    "Beli Putus"
  );
  const [tenure, setTenure] = useState("3");
  const [withSubscription, setWithSubscription] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [address, setAddress] = useState("");
  const [note, setNote] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitted, setSubmitted] = useState<{ opportunity_id: string } | null>(null);

  useEffect(() => {
    apiGet<Product[]>("ilife_orders.ilife.api.public.products")
      .then((rows) => {
        setProducts(rows);
        if (!params.get("product") && rows.length) {
          setProductCode(rows[0].code);
        }
      })
      .catch((e) => setError(String(e)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const product = products.find((p) => p.code === productCode);
  const plan = product?.plans.find((pl) => pl.tenure_years === tenure);

  const submit = async () => {
    setError(null);
    if (!productCode || !name || !email) {
      setError("Produk, nama, dan email wajib diisi.");
      return;
    }
    setLoading(true);
    try {
      const res = await apiPost<{ opportunity_id: string }>(
        "ilife_orders.ilife.api.public.create_consultation",
        {
          product_code: productCode,
          purchase_type: purchaseType,
          tenure_years: purchaseType === "Cicilan" ? tenure : "",
          include_subscription: product?.product_type === "Subscription" ? 0 : withSubscription ? 1 : 0,
          customer_name: name,
          email,
          phone,
          address,
          consultation_note: note,
        }
      );
      setSubmitted(res);
      setLoading(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setLoading(false);
    }
  };

  if (submitted) {
    return (
      <div className="card">
        <div className="alert ok">
          <b>Permintaan konsultasi berhasil diajukan!</b>
        </div>
        <p style={{ marginTop: 14 }}>
          Nomor permintaan Anda:{" "}
          <span className="product-code">{submitted.opportunity_id}</span>
        </p>
        <p className="muted">
          Tim sales kami akan meninjau permintaan Anda dan mengirimkan penawaran
          + link tanda tangan melalui email yang Anda daftarkan. Pantau
          perkembangannya di halaman status.
        </p>
        <div style={{ marginTop: 16, display: "flex", gap: 10 }}>
          <Link
            className="btn btn-outline"
            href={`/status?order=${submitted.opportunity_id}&email=${encodeURIComponent(email)}`}
          >
            Lihat Status
          </Link>
          <Link className="btn" href="/">
            Kembali ke Produk
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div>
      <h1 className="page-title">Ajukan Konsultasi</h1>
      <p className="page-subtitle">
        Isi kebutuhan Anda — tim sales kami akan menghubungi dan mengirimkan
        penawaran resmi untuk ditandatangani secara elektronik.
      </p>

      <div className="card">
        <div className="form-grid">
          <label className="field full">
            Produk
            <select
              value={productCode}
              onChange={(e) => {
                  setProductCode(e.target.value);
                  if (products.find((p) => p.code === e.target.value)?.product_type === "Subscription") {
                    setWithSubscription(false);
                  }
                }}
            >
              {products.map((p) => (
                <option key={p.code} value={p.code}>
                  {p.product_name} — {idr(p.outright_price)}
                </option>
              ))}
            </select>
          </label>

          <div className="field full">
            Skema Pembelian
            <div className="radio-row">
              <label
                className={`radio-card ${purchaseType === "Beli Putus" ? "checked" : ""}`}
              >
                <input
                  type="radio"
                  checked={purchaseType === "Beli Putus"}
                  onChange={() => setPurchaseType("Beli Putus")}
                />
                Beli Putus — {product ? idr(product.outright_price) : "-"}
              </label>
              <label
                className={`radio-card ${purchaseType === "Cicilan" ? "checked" : ""}`}
              >
                <input
                  type="radio"
                  checked={purchaseType === "Cicilan"}
                  onChange={() => setPurchaseType("Cicilan")}
                />
                Cicilan + servis filter + garansi penuh
              </label>
            </div>
          </div>

          {purchaseType === "Cicilan" && (
            <>
              <label className="field">
                Tenor
                <select value={tenure} onChange={(e) => setTenure(e.target.value)}>
                  <option value="3">3 tahun</option>
                  <option value="5">5 tahun</option>
                  <option value="7">7 tahun</option>
                </select>
              </label>
              <div className="field" style={{ alignSelf: "end" }}>
                <span className="badge info">
                  {plan
                    ? `DP ${idr(plan.down_payment)} + ${idr(plan.monthly_amount)}/bln`
                    : "-"}
                </span>
              </div>
            </>
          )}

          {product?.product_type !== "Subscription" && (
            <div className="field full">
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={withSubscription}
                  onChange={(e) => setWithSubscription(e.target.checked)}
                />
                Tambah subscription on-demand filter &amp; servis (Rp
                {idr(product?.subscription_price ?? 1500000)}/tahun)
              </label>
            </div>
          )}

          <label className="field">
            Nama Lengkap *
            <input value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="field">
            Email *
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
          <label className="field">
            No. HP
            <input value={phone} onChange={(e) => setPhone(e.target.value)} />
          </label>
          <label className="field">
            Alamat
            <input value={address} onChange={(e) => setAddress(e.target.value)} />
          </label>
          <label className="field full">
            Catatan Konsultasi
            <textarea
              rows={3}
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
          </label>
        </div>

        {error && (
          <p className="alert err" style={{ marginTop: 14 }}>
            {error}
          </p>
        )}
        <div style={{ marginTop: 16 }}>
          <button className="btn" onClick={submit} disabled={loading}>
            {loading ? "Mengirim..." : "Ajukan Konsultasi"}
          </button>
        </div>
      </div>
    </div>
  );
}

export default function NewOrderPage() {
  return (
    <main className="container">
      <Suspense fallback={<p className="muted">Memuat...</p>}>
        <OrderForm />
      </Suspense>
    </main>
  );
}
