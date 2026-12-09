// i-Life: tombol sekali klik di Opportunity (sales rep)
frappe.ui.form.on("Opportunity", {
  refresh(frm) {
    if (frm.is_new()) return;
    frm.set_intro(
      __(
        'Customer mengajukan konsultasi via website. Klik "Buat Quotation & Link Sign" untuk membuat penawaran + link tanda tangan customer.'
      ),
      "blue"
    );
    frm.add_custom_button(
      __("Buat Quotation & Link Sign"),
      () => {
        frappe.call({
          method: "ilife_orders.ilife.api.desk.create_quotation_from_opportunity",
          args: { opportunity_name: frm.doc.name },
          freeze: true,
          freeze_message: __("Membuat quotation & link..."),
          callback: (r) => {
            if (!r.message) return;
            frappe.msgprint({
              title: __("Quotation dibuat"),
              message: __("Quotation <b>{0}</b> berhasil dibuat.", [r.message.quotation]),
              indicator: "green",
            });
            frappe.ilife.show_sign_link_dialog(r.message);
            frm.reload_doc();
          },
        });
      },
      __("i-Life")
    );
  },
});
