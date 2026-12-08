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
website_theme = "i-Life Blue"

doctype_js = {"Quotation": "quotation", "Opportunity": "opportunity"}

# PostgreSQL-safe item search (menggantikan erpnext.controllers.queries.item_query
# yang memakai sintaks MySQL di pg 15.128)
standard_queries = {"Item": "ilife_orders.ilife.queries.item_query"}
