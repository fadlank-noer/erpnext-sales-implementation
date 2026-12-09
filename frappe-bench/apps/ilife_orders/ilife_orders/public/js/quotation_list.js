// i-Life: kolom "Link Tanda Tangan" di list Quotation.
// Klik link = buka tab baru, klik ikon clipboard = copy link untuk customer.
//
// Catatan: ERPNext juga mendaftarkan frappe.listview_settings["Quotation"] dari
// file doctype-nya saat list dibuka (setelah app_include_js), sehingga assignment
// biasa bisa tertimpa. Di sini dipakai property accessor supaya setting i-Life
// selalu ikut tergabung, urutan load apa pun.
(function () {
  var DOCTYPE = "Quotation";
  var registry = frappe.listview_settings || (frappe.listview_settings = {});

  var OURS = {
    add_fields: [
      "ilife_sign_url",
      "ilife_sign_token",
      "ilife_signature",
      "ilife_flow_status",
      "ilife_signer_name",
    ],
    // in_list_view default dipotong 6 kolom -> naikkan supaya kolom link tampil
    total_fields: 12,
    formatters: {
      ilife_sign_url: function (value) {
        if (!value) return '<span class="text-muted">-</span>';
        var url = frappe.utils.escape_html(value);
        var label = frappe.utils.escape_html(shortLinkUrl(value));
        return (
          '<span class="ilife-link-cell" style="display:inline-flex;align-items:center;gap:6px;max-width:100%">' +
          '<a href="' +
          url +
          '" target="_blank" rel="noopener" title="' +
          url +
          '" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' +
          label +
          "</a>" +
          '<a href="#" class="ilife-copy" title="' +
          __("Salin link") +
          '" data-url="' +
          url +
          '">&#128203;</a>' +
          "</span>"
        );
      },
      ilife_flow_status: function (value) {
        if (!value) return "";
        var color =
          value === "Lunas"
            ? "green"
            : value === "Ditandatangani"
              ? "blue"
              : value === "Menunggu Pembayaran"
                ? "orange"
                : "gray";
        return (
          '<span class="indicator-pill ' +
          color +
          '">' +
          frappe.utils.escape_html(value) +
          "</span>"
        );
      },
    },
  };

  var base = registry[DOCTYPE] || {};

  function merged() {
    var baseFields = base.add_fields || [];
    var all = baseFields.slice();
    OURS.add_fields.forEach(function (f) {
      if (all.indexOf(f) === -1) all.push(f);
    });
    return Object.assign({}, base, {
      add_fields: all,
      total_fields: Math.max(base.total_fields || 0, OURS.total_fields),
      formatters: Object.assign({}, base.formatters || {}, OURS.formatters),
    });
  }

  try {
    Object.defineProperty(registry, DOCTYPE, {
      configurable: true,
      enumerable: true,
      get: merged,
      set: function (value) {
        base = value || {};
      },
    });
  } catch (e) {
    // fallback: kalau tidak bisa defineProperty, gabungkan manual
    registry[DOCTYPE] = merged();
  }

  // delegasi klik ikon clipboard (formatter bisa re-render berkali-kali)
  $(document)
    .off("click.ilifeCopyLink")
    .on("click.ilifeCopyLink", ".ilife-link-cell .ilife-copy", function (e) {
      e.preventDefault();
      e.stopPropagation();
      var url = $(this).attr("data-url");
      if (!url) return;
      frappe.ilife.copy_text(url).then(function (ok) {
        frappe.ilife.toast(ok ? __("Link disalin") : url, ok ? "green" : "orange");
      });
    });
})();

function shortLinkUrl(url) {
  var out = String(url).replace(/^https?:\/\//, "");
  if (out.length > 46) out = out.slice(0, 20) + "..." + out.slice(-22);
  return out;
}
