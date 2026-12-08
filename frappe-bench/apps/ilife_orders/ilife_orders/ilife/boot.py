"""Terapkan pg-compat patches di setiap worker begitu ada session baru.

Dipanggil via hook on_session_creation supaya patch (item_query pg-safe,
outstanding fallback, FORCE INDEX stripping) aktif di worker yang menangani
login - sebelum pengguna mana pun menjalankan link search.
"""

import frappe


def on_session_creation():
    try:
        import ilife_orders  # noqa: F401  (menjalankan semua patch di __init__)

        ilife_orders._patch_pg_force_index()
        ilife_orders._patch_pg_get_outstanding_invoices()
        ilife_orders._patch_pg_item_query()
    except Exception:
        pass
