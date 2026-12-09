// i-Life: helper bersama di desk ERPNext (copy link, dialog link tanda tangan).
(function () {
  if (frappe.ilife) return;

  function fallback_copy(text) {
    var el = document.createElement("textarea");
    el.value = text;
    el.setAttribute("readonly", "");
    el.style.position = "fixed";
    el.style.top = "-1000px";
    el.style.left = "-1000px";
    document.body.appendChild(el);
    el.select();
    el.setSelectionRange(0, text.length);
    var ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (e) {
      ok = false;
    }
    document.body.removeChild(el);
    return ok;
  }

  function copy_text(text) {
    text = text || "";
    if (!text) return Promise.resolve(false);
    // desk biasanya diakses via http://<site>:8006 (bukan secure context) ->
    // navigator.clipboard tidak tersedia, pakai fallback execCommand.
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard
        .writeText(text)
        .then(function () {
          return true;
        })
        .catch(function () {
          return fallback_copy(text);
        });
    }
    return Promise.resolve(fallback_copy(text));
  }

  function toast(message, indicator) {
    if (frappe.show_alert) {
      frappe.show_alert({ message: message, indicator: indicator || "green" });
    }
  }

  function show_sign_link_dialog(data) {
    var url = data.sign_url || "";
    var email = data.email || "";
    var expiry = data.sign_expiry || "";
    if (!url) {
      frappe.msgprint(__("Link tanda tangan belum dibuat."));
      return;
    }
    var dialog = new frappe.ui.Dialog({
      title: __("Link Tanda Tangan Customer"),
      size: "large",
      fields: [
        {
          fieldtype: "HTML",
          fieldname: "intro",
          options:
            '<p class="text-muted">Bagikan link ini ke customer (WhatsApp / email). ' +
            "Customer membuka link, menggambar tanda tangan, lalu membayar bon pre-payment.</p>",
        },
        {
          fieldtype: "Data",
          fieldname: "sign_url",
          label: __("Link"),
          default: url,
          read_only: 1,
        },
        {
          fieldtype: "Data",
          fieldname: "email",
          label: __("Email Customer"),
          default: email,
          read_only: 1,
        },
        {
          fieldtype: "Data",
          fieldname: "expiry",
          label: __("Berlaku Sampai"),
          default: expiry,
          read_only: 1,
        },
      ],
      primary_action_label: __("Salin Link"),
      primary_action: function () {
        copy_text(url).then(function (ok) {
          toast(ok ? __("Link disalin ke clipboard") : __("Gagal menyalin, salin manual ya"), ok ? "green" : "orange");
          if (ok) dialog.hide();
        });
      },
    });
    dialog.set_secondary_action_label(__("Buka di Tab Baru"));
    dialog.set_secondary_action(function () {
      window.open(url, "_blank", "noopener");
    });
    dialog.show();

    // klik field = select all (memudahkan copy manual bila clipboard diblokir)
    var $input = dialog.fields_dict.sign_url.$input;
    $input.on("focus click", function () {
      this.select();
    });
  }

  frappe.ilife = {
    copy_text: copy_text,
    toast: toast,
    show_sign_link_dialog: show_sign_link_dialog,
  };
})();
