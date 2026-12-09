export type SubscriptionInfo = {
  name: string;
  plan: string | null;
  plans: { plan: string; qty: number; cost: number }[];
  items: {
    plan: string;
    item: string | null;
    item_name: string | null;
    cost: number;
  }[];
  status: string;
  start_date: string;
  end_date: string;
  days_remaining: number | null;
  annual_price: number;
  sales_order: string;
  company: string;
};

const idr = (n: number) => "Rp" + Math.round(n || 0).toLocaleString("id-ID");

const fmtDate = (value: string) => {
  if (!value) return "-";
  const d = new Date(value);
  return Number.isNaN(d.getTime())
    ? value
    : d.toLocaleDateString("id-ID", {
        day: "2-digit",
        month: "long",
        year: "numeric",
      });
};

/** Kartu membership subscription (data dari native ERPNext Subscription). */
export default function MembershipCard({
  subscription,
}: {
  subscription: SubscriptionInfo;
}) {
  const active = subscription.status === "Active";
  const days = subscription.days_remaining;
  return (
    <div className="membership-card">
      <div className="membership-head">
        <div>
          <span className={`badge ${active ? "ok" : "warn"}`}>
            {active ? "Membership aktif" : subscription.status}
          </span>
          <h3 className="membership-title">
            {subscription.items[0]?.item_name ||
              subscription.plan ||
              "Langganan i-Life"}
          </h3>
          <p className="muted" style={{ margin: "2px 0 0" }}>
            {subscription.plan || "-"} · {idr(subscription.annual_price)}/tahun
          </p>
        </div>
        {typeof days === "number" && (
          <div className="membership-days">
            <b>{days > 0 ? days : 0}</b>
            <span>hari tersisa</span>
          </div>
        )}
      </div>

      <table className="data-table" style={{ marginTop: 12 }}>
        <tbody>
          <tr>
            <td>Periode</td>
            <td>
              {fmtDate(subscription.start_date)} — {fmtDate(subscription.end_date)}
            </td>
          </tr>
          <tr>
            <td>Status</td>
            <td>
              <span className={`badge ${active ? "ok" : "warn"}`}>
                {subscription.status}
              </span>
            </td>
          </tr>
          <tr>
            <td>Biaya</td>
            <td>{idr(subscription.annual_price)}/tahun</td>
          </tr>
          {subscription.items.length > 1 && (
            <tr>
              <td>Layanan</td>
              <td>
                {subscription.items.map((i) => i.item_name || i.plan).join(", ")}
              </td>
            </tr>
          )}
          <tr>
            <td>ID Membership</td>
            <td>
              <span className="product-code">{subscription.name}</span>
            </td>
          </tr>
          <tr>
            <td>Sales Order</td>
            <td>{subscription.sales_order}</td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}
