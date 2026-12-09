// i-Life: cek status pembayaran Midtrans langsung dari Sales Order (tanpa webhook).
frappe.ui.form.on("Sales Order", {
  refresh(frm) {
    if (frm.doc.__islocal || frm.doc.docstatus === 2) return;

    const paid =
      Number(frm.doc.advance_paid || 0) > 0 ||
      ["Lunas", "Paid", "Settlement", "Capture", "Mock"].includes(
        frm.doc.ilife_payment_status
      );

    if (frm.doc.ilife_midtrans_order_id && !paid) {
      frm.add_custom_button(
        __("Cek Status Midtrans"),
        () => check_midtrans(frm),
        __("i-Life")
      );
    }

    // Order langganan/layanan tidak punya Delivery Note -> sediakan tombol
    // selesai langsung supaya status customer tidak menggantung di Paid.
    if (frm.doc.is_subscription && paid && !frm.doc.ilife_done) {
      frm.add_custom_button(
        __("Selesaikan Pesanan (Done)"),
        () => mark_done(frm),
        __("i-Life")
      );
    }

    // Order produk: alur delivery native (Delivery Note).
    const delivered =
      Number(frm.doc.per_delivered || 0) >= 100 ||
      frm.doc.status === "Completed" ||
      Boolean(frm.doc.ilife_done);
    if (!frm.doc.is_subscription && paid && !delivered) {
      if (!frm.doc.ilife_delivery_note) {
        frm.add_custom_button(
          __("Mulai Pengiriman"),
          () => start_delivery(frm),
          __("i-Life")
        );
      } else {
        frm.add_custom_button(
          __("Selesaikan Pengiriman"),
          () => complete_delivery(frm),
          __("i-Life")
        );
      }
    }
    if (frm.doc.ilife_delivery_note) {
      frm.add_custom_button(
        __("Lihat Delivery Note"),
        () =>
          frappe.set_route("Form", "Delivery Note", frm.doc.ilife_delivery_note),
        __("i-Life")
      );
    }

    if (delivered) {
      frm.dashboard.set_headline(__("Pesanan sudah diselesaikan (Done)"));
    }

    if (frm.doc.ilife_subscription) {
      frm.add_custom_button(
        __("Lihat Subscription"),
        () =>
          frappe.set_route("Form", "Subscription", frm.doc.ilife_subscription),
        __("i-Life")
      );
    }
  },
});

function mark_done(frm) {
  frappe.confirm(
    __(
      "Tandai pesanan ini selesai? Status customer akan berubah menjadi Done dan membership tetap aktif."
    ),
    () =>
      frappe
        .call({
          method: "ilife_orders.ilife.api.desk.mark_order_done",
          args: { sales_order: frm.doc.name },
          freeze: true,
          freeze_message: __("Menyelesaikan pesanan..."),
        })
        .then((r) => {
          const d = r.message || {};
          frappe.msgprint({
            title: __("Pesanan Selesai"),
            indicator: "green",
            message:
              `<b>${frappe.utils.escape_html(d.sales_order || frm.doc.name)}</b> — Done.` +
              (d.subscription
                ? `<br>${__("Membership")}: <b>${frappe.utils.escape_html(
                    d.subscription.name
                  )}</b> (s/d ${d.subscription.end_date || "-"})`
                : ""),
          });
          frm.reload_doc();
        })
  );
}

function check_midtrans(frm) {
  frappe
    .call({
      method: "ilife_orders.ilife.api.desk.check_payment_status",
      args: { sales_order: frm.doc.name },
      freeze: true,
      freeze_message: __("Menghubungi Midtrans..."),
    })
    .then((r) => {
      const d = r.message || {};
      const lines = [];
      lines.push(
        `${__("Midtrans Order ID")}: <b>${frappe.utils.escape_html(
          frm.doc.ilife_midtrans_order_id || "-"
        )}</b>`
      );
      lines.push(
        `${__("Transaction Status")}: <b>${frappe.utils.escape_html(
          d.transaction_status || "-"
        )}</b>`
      );
      lines.push(
        `${__("Payment Status")}: <b>${frappe.utils.escape_html(
          d.payment_status || "-"
        )}</b>`
      );
      if (d.message) lines.push(`<span class="text-muted">${d.message}</span>`);
      if (d.subscription) {
        lines.push(
          `${__("Membership")}: <b>${frappe.utils.escape_html(
            d.subscription.name
          )}</b> (${d.subscription.status}, s/d ${
            d.subscription.end_date || "-"
          })`
        );
      }
      frappe.msgprint({
        title: d.paid
          ? __("Pembayaran Diterima")
          : __("Status Pembayaran Midtrans"),
        indicator: d.paid ? "green" : "orange",
        message: lines.join("<br>"),
      });
      frm.reload_doc();
    });
}

function start_delivery(frm) {
  frappe
    .call({
      method: "ilife_orders.ilife.api.desk.start_delivery",
      args: { sales_order: frm.doc.name },
      freeze: true,
      freeze_message: __("Membuat Delivery Note..."),
    })
    .then((r) => {
      const d = r.message || {};
      frappe.msgprint({
        title: __("Delivery Note Dibuat"),
        indicator: "blue",
        message: `${__("Draft Delivery Note")}: <b>${frappe.utils.escape_html(
          d.delivery_note || "-"
        )}</b><br>${__(
          "Buka Delivery Note untuk cek barang, lalu klik 'Selesaikan Pengiriman'."
        )}`,
      });
      frm.reload_doc();
    });
}

function complete_delivery(frm) {
  const dn = frm.doc.ilife_delivery_note;
  frappe.confirm(
    __("Submit Delivery Note {0} dan tandai pesanan selesai?", [dn]),
    () =>
      frappe
        .call({
          method: "ilife_orders.ilife.api.desk.complete_delivery",
          args: { sales_order: frm.doc.name, delivery_note: dn },
          freeze: true,
          freeze_message: __("Menyelesaikan pengiriman..."),
        })
        .then((r) => {
          const d = r.message || {};
          frappe.msgprint({
            title: __("Pengiriman Selesai"),
            indicator: "green",
            message:
              `${__("Delivery Note")}: <b>${frappe.utils.escape_html(
                d.delivery_note || dn
              )}</b><br>` +
              `${__("Status Sales Order")}: <b>${frappe.utils.escape_html(
                d.so_status || "-"
              )}</b> · ${__("Delivered")}: ${d.per_delivered || 0}%`,
          });
          frm.reload_doc();
        })
  );
}
