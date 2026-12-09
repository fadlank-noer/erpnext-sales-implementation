"""Upgrade field tanda tangan ke tipe "Signature" native + kolom link di Quotation.

ilife_signature sebelumnya "Attach Image" (menyimpan file_url). Setelah patch ini
field bertipe "Signature" (docs.frappe.io/erpnext/electronic-signature) yang
menyimpan data URL hasil draw sign. Idempotent.
"""

from ilife_orders.ilife.install import (
    backfill_sign_urls,
    create_custom_fields,
    migrate_sales_order_flags,
    sync_custom_fields,
)


def execute():
    # buat field baru (mis. Subscription.ilife_sales_order) lalu sinkronkan
    # properti field lama (Signature, kolom link, dll)
    create_custom_fields()
    sync_custom_fields()
    migrate_sales_order_flags()
    backfill_sign_urls()
