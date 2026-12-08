import Link from "next/link";
import { frappeGet } from "@/lib/frappe";

export const dynamic = "force-dynamic";

type Plan = {
  tenure_years: string;
  down_payment: number;
  monthly_amount: number;
};
type Product = {
  name: string;
  code: string;
  product_name: string;
  description: string;
  outright_price: number;
  subscription_price: number;
  warranty_years: number;
  plans: Plan[];
};

const idr = (n: number) => "Rp" + Math.round(n || 0).toLocaleString("id-ID");

export default async function Home() {
  let products: Product[] = [];
  let error: string | null = null;
  try {
    products = await frappeGet<Product[]>(
      "ilife_orders.ilife.api.public.products"
    );
  } catch (e) {
    error = e instanceof Error ? e.message : String(e);
  }

  return (
    <main className="container">
      <h1 className="page-title">Water Purifier i-Life</h1>
      <p className="page-subtitle">
        Beli putus atau cicilan 3/5/7 tahun — sudah termasuk paket servis filter
        rutin dan garansi penuh. Tambahkan subscription on-demand filter &amp;
        servis hanya Rp{idr(1500000)}/tahun.
      </p>

      {error && (
        <div className="alert err">
          Gagal mengambil data produk dari ERP: {error}
        </div>
      )}

      <div className="grid-products">
        {products.map((p) => (
          <div key={p.name} className="card product-card">
            <span className="product-code">{p.code}</span>
            <h3 className="product-name">{p.product_name}</h3>
            <p className="product-desc">{p.description}</p>

            <div className="price-row">
              <span className="price-big">{idr(p.outright_price)}</span>
              <span className="price-label">Beli Putus (produk saja)</span>
            </div>

            <table className="plan-table">
              <thead>
                <tr>
                  <th>Cicilan</th>
                  <th>DP</th>
                  <th>Per Bulan</th>
                </tr>
              </thead>
              <tbody>
                {p.plans.map((pl) => (
                  <tr key={pl.tenure_years}>
                    <td>{pl.tenure_years} tahun</td>
                    <td>{idr(pl.down_payment)}</td>
                    <td>{idr(pl.monthly_amount)}/bln</td>
                  </tr>
                ))}
              </tbody>
            </table>

            <span className="muted">
              Cicilan termasuk paket servis filter &amp; garansi penuh selama
              masa tenor. Subscription on-demand: {idr(p.subscription_price)}
              /tahun.
            </span>

            <Link className="btn" href={`/order/new?product=${p.code}`}>
              Ajukan Konsultasi
            </Link>
          </div>
        ))}
      </div>
    </main>
  );
}
