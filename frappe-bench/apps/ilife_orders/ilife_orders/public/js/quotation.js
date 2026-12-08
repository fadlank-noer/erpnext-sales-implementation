// i-Life: tombol "Buat Link Tanda Tangan" di form Quotation (sales rep)
frappe.ui.form.on('Quotation', {
  refresh(frm) {
    if (frm.doc.docstatus === 0 && !frm.doc.__islocal && frm.doc.items && frm.doc.items.length) {
      frm.add_custom_button('Buat Link Tanda Tangan', () => {
        frappe.call({
          method: 'ilife_orders.ilife.api.desk.make_sign_link',
          args: { quotation_name: frm.doc.name },
          freeze: true,
          freeze_message: 'Membuat link...',
          callback: (r) => {
            if (!r.message) return;
            const url = `${window.location.origin}${r.message.sign_url}`;
            frappe.msgprint({
              title: 'Link Tanda Tangan Customer',
              message: `Bagikan link ini ke <b>${frm.doc.ilife_email || 'customer'}</b>:<br><br>
                <a href="${url}" target="_blank"><b>${url}</b></a>`,
              indicator: 'blue',
            });
            frm.reload_doc();
          },
        });
      }, __('i-Life'));
    }
  },
});
