// i-Life: link tanda tangan customer di form Quotation (sales rep).
//
// - "Generate Link Tanda Tangan"  : membuat token acak BARU + link siap kirim
// - "Salin Link Tanda Tangan"     : copy link yang sudah ada (tanpa regenerate)
// - tombol "Salin" kecil di bawah field Link Tanda Tangan
frappe.ui.form.on("Quotation", {
  refresh(frm) {
    if (frm.doc.__islocal) return;

    const signed = Boolean(frm.doc.ilife_signature);
    const has_items = (frm.doc.items || []).length > 0;
    const cancelled = frm.doc.docstatus === 2;

    if (!signed && has_items && !cancelled) {
      frm.add_custom_button(
        __("Generate Link Tanda Tangan"),
        () => generate_link(frm),
        __("i-Life")
      );
    }

    if (!signed && frm.doc.ilife_sign_token) {
      frm.add_custom_button(
        __("Salin Link Tanda Tangan"),
        () => copy_existing_link(frm),
        __("i-Life")
      );
      frm.add_custom_button(
        __("Lihat/Buka Link Tanda Tangan"),
        () => open_existing_link(frm),
        __("i-Life")
      );
    }

    if (signed) {
      frm.dashboard.set_headline(
        __("Sudah ditandatangani oleh {0}", [frm.doc.ilife_signer_name || __("customer")])
      );
      // pembayaran bisa dicek manual (tanpa webhook)
      frm.add_custom_button(
        __("Cek Status Midtrans"),
        () => {
          frappe
            .call({
              method: "ilife_orders.ilife.api.desk.check_payment_status",
              args: { quotation: frm.doc.name },
              freeze: true,
              freeze_message: __("Menghubungi Midtrans..."),
            })
            .then((r) => {
              const d = r.message || {};
              const lines = [
                `${__("Transaction Status")}: <b>${frappe.utils.escape_html(
                  d.transaction_status || "-"
                )}</b>`,
                `${__("Payment Status")}: <b>${frappe.utils.escape_html(
                  d.payment_status || "-"
                )}</b>`,
              ];
              if (d.subscription) {
                lines.push(
                  `${__("Membership")}: <b>${frappe.utils.escape_html(
                    d.subscription.name
                  )}</b> (s/d ${d.subscription.end_date || "-"})`
                );
              }
              if (d.message) lines.push(`<span class="text-muted">${d.message}</span>`);
              frappe.msgprint({
                title: d.paid
                  ? __("Pembayaran Diterima")
                  : __("Status Pembayaran Midtrans"),
                indicator: d.paid ? "green" : "orange",
                message: lines.join("<br>"),
              });
              frm.reload_doc();
            });
        },
        __("i-Life")
      );
    }

    // Pastikan field link terisi walau dokumen lama hanya punya token / URL relatif.
    if (
      frm.doc.ilife_sign_token &&
      (!frm.doc.ilife_sign_url || !/^https?:\/\//.test(frm.doc.ilife_sign_url))
    ) {
      frappe
        .call({
          method: "ilife_orders.ilife.api.desk.get_sign_link",
          args: { quotation_name: frm.doc.name },
        })
        .then((r) => {
          if (r.message && r.message.sign_url) {
            frm.doc.ilife_sign_url = r.message.sign_url;
            frm.refresh_field("ilife_sign_url");
            render_inline_copy(frm);
          }
        });
    } else {
      render_inline_copy(frm);
    }
  },
});

function generate_link(frm) {
  const already = frm.doc.ilife_sign_token;
  const run = () =>
    frappe
      .call({
        method: "ilife_orders.ilife.api.desk.make_sign_link",
        args: { quotation_name: frm.doc.name, regenerate: 1 },
        freeze: true,
        freeze_message: __("Membuat link tanda tangan..."),
      })
      .then((r) => {
        if (!r.message) return;
        frm.doc.ilife_sign_url = r.message.sign_url;
        frm.reload_doc();
        frappe.ilife.show_sign_link_dialog(r.message);
      });

  if (already) {
    frappe.confirm(
      __(
        "Link tanda tangan lama akan diganti dengan link acak baru (link lama tidak berlaku lagi). Lanjutkan?"
      ),
      run
    );
  } else {
    run();
  }
}

function copy_existing_link(frm) {
  frappe
    .call({
      method: "ilife_orders.ilife.api.desk.get_sign_link",
      args: { quotation_name: frm.doc.name },
    })
    .then((r) => {
      if (!r.message || !r.message.exists || !r.message.sign_url) {
        frappe.msgprint(__("Link belum ada. Klik 'Generate Link Tanda Tangan' dulu."));
        return;
      }
      frm.doc.ilife_sign_url = r.message.sign_url;
      frm.refresh_field("ilife_sign_url");
      frappe.ilife.copy_text(r.message.sign_url).then((ok) => {
        frappe.ilife.toast(
          ok ? __("Link disalin: {0}", [r.message.sign_url]) : r.message.sign_url,
          ok ? "green" : "orange"
        );
      });
    });
}

function open_existing_link(frm) {
  frappe
    .call({
      method: "ilife_orders.ilife.api.desk.get_sign_link",
      args: { quotation_name: frm.doc.name },
    })
    .then((r) => {
      if (!r.message || !r.message.sign_url) {
        frappe.msgprint(__("Link belum ada. Klik 'Generate Link Tanda Tangan' dulu."));
        return;
      }
      frappe.ilife.show_sign_link_dialog(r.message);
    });
}

function render_inline_copy(frm) {
  const field = frm.fields_dict.ilife_sign_url;
  if (!field) return;
  const $wrapper = field.$wrapper;
  $wrapper.find(".ilife-copy-inline").remove();
  if (!frm.doc.ilife_sign_url) return;

  const url = frm.doc.ilife_sign_url;
  $(
    '<div class="ilife-copy-inline" style="margin-top:6px;display:flex;gap:6px;flex-wrap:wrap">' +
      '<button class="btn btn-xs btn-default ilife-copy-btn">' +
      __("Salin Link") +
      "</button>" +
      '<button class="btn btn-xs btn-default ilife-open-btn">' +
      __("Buka") +
      "</button>" +
      "</div>"
  )
    .on("click", ".ilife-copy-btn", (e) => {
      e.preventDefault();
      frappe.ilife.copy_text(url).then((ok) => {
        frappe.ilife.toast(ok ? __("Link disalin") : url, ok ? "green" : "orange");
      });
    })
    .on("click", ".ilife-open-btn", (e) => {
      e.preventDefault();
      window.open(url, "_blank", "noopener");
    })
    .appendTo($wrapper);
}
