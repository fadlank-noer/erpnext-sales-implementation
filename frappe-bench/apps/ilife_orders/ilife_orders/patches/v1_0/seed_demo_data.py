import frappe
from ilife_orders.ilife.install import seed_products, setup_demo_company


def execute():
    """Seed company demo + produk (idempotent). Company dibuat best-effort:
    kegagalan tidak boleh menggagalkan seed produk."""
    try:
        setup_demo_company()
    except Exception:
        frappe.log_error("setup_demo_company failed during patch", "ilife_orders")
        frappe.db.rollback()
    seed_products()
