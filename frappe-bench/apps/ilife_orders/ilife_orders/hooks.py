app_name = "ilife_orders"
app_title = "i-Life Orders"
app_publisher = "i-Life"
app_description = "Sales Order, Electronic Signature & Payment Management for i-Life Water Purifier"
app_email = "dev@ilife.local"
app_license = "mit"

# called after app installation on a site
after_install = "ilife_orders.ilife.install.after_install"
on_session_creation = "ilife_orders.ilife.boot.on_session_creation"

app_include_css = "/assets/ilife_orders/css/ilife_theme.css"
web_include_css = "/assets/ilife_orders/css/ilife_theme.css"
# frappe 15.130 tidak lagi memuat hook doctype_js/doctype_list_js otomatis ->
# semua handler form/list i-Life dimuat lewat app_include_js (universal di desk).
# naikkan versi ini setiap kali file JS di bawah berubah -> browser tidak pakai cache lama
ILIFE_ASSET_VERSION = "2026-12-09.3"
app_include_js = [
    f"/assets/ilife_orders/js/ilife_common.js?v={ILIFE_ASSET_VERSION}",
    f"/assets/ilife_orders/js/quotation.js?v={ILIFE_ASSET_VERSION}",
    f"/assets/ilife_orders/js/opportunity.js?v={ILIFE_ASSET_VERSION}",
    f"/assets/ilife_orders/js/quotation_list.js?v={ILIFE_ASSET_VERSION}",
    f"/assets/ilife_orders/js/sales_order.js?v={ILIFE_ASSET_VERSION}",
]
website_theme = "i-Life Blue"

# PostgreSQL-safe item search (menggantikan erpnext.controllers.queries.item_query
# yang memakai sintaks MySQL di pg 15.128)
standard_queries = {"Item": "ilife_orders.ilife.queries.item_query"}
