// i-Life: tombol sekali klik di Opportunity (sales rep)
frappe.ui.form.on('Opportunity', {
  refresh(frm) {
    if (frm.is_new()) return;
    frm.set_intro(
      __('Customer mengajukan konsultasi via website. Klik "Buat Quotation & Link Sign" untuk membuat penawaran + link tanda tangan customer.'),
      'blue'
    );
    frm.add_custom_button('Buat Quotation & Link Sign', () => {
      frappe.call({
        method: 'ilife_orders.ilife.api.desk.create_quotation_from_opportunity',
        args: { opportunity_name: frm.doc.name },
        freeze: true,
        freeze_message: 'Membuat quotation & link...',
        callback: (r) => {
          if (!r.message) return;
          const url = `${window.location.origin}${r.message.sign_url}`;
          frappe.msgprint({
            title: 'Quotation & Link Tanda Tangan',
            message: `Quotation <b>${r.message.quotation}</b> dibuat.<br><br>
              Bagikan link ini ke customer:<br><a href="${url}" target="_blank"><b>${url}</b></a>`,
            indicator: 'blue',
          });
          frm.reload_doc();
        },
      });
    }, __('i-Life'));
  },
});
