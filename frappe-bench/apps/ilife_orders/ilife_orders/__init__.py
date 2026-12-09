"""ilife_orders - integrasi Midtrans + signing di atas doctype native ERPNext.

Berisi compat patch PostgreSQL untuk erpnext 15.128 (lihat fungsi di bawah).
"""

__version__ = "2.0.0"


def _patch_pg_get_outstanding_invoices():
    """erpnext 15.128 + PostgreSQL: get_outstanding_invoices memakai CTE yang
    gagal di Postgres ('account' tidak ada di GROUP BY). Padahal dipakai saat
    insert Payment Entry dengan reference Sales Order. Fallback: hitung manual
    outstanding = grand_total - advance_paid per voucher."""
    try:
        from erpnext.accounts import utils as acc_utils
    except ImportError:
        return

    if getattr(acc_utils.get_outstanding_invoices, "_ilife_pg_patched", False):
        return

    original = getattr(acc_utils, "get_outstanding_invoices", None)
    if original is None:
        return

    def patched(party_type=None, party=None, account=None, **kwargs):
        import frappe as _frappe

        _frappe.db.savepoint("ilife_pg_outstanding")
        try:
            return original(party_type, party, account, **kwargs)
        except Exception as exc:
            _frappe.db.rollback(save_point="ilife_pg_outstanding")
            if "GROUP BY" not in str(exc) and "must appear" not in str(exc):
                raise

        import frappe
        from frappe.utils import flt, getdate

        vouchers = kwargs.get("vouchers") or []
        posting_date = kwargs.get("posting_date")
        results = []
        for voucher in vouchers:
            voucher_type = voucher.get("voucher_type")
            voucher_no = voucher.get("voucher_no")
            if voucher_type == "Sales Order":
                doc = frappe.get_doc("Sales Order", voucher_no)
                outstanding = flt(doc.grand_total) - flt(doc.advance_paid)
                if outstanding > 0.005:
                    results.append(
                        frappe._dict(
                            {
                                "account": account[0] if isinstance(account, (list, tuple)) and account else None,
                                "voucher_type": voucher_type,
                                "voucher_no": voucher_no,
                                "voucher_date": getdate(doc.transaction_date),
                                "posting_date": getdate(posting_date) if posting_date else getdate(doc.transaction_date),
                                "total_amount": flt(doc.grand_total),
                                "invoice_amount_in_account_currency": flt(doc.grand_total),
                                "outstanding_in_account_currency": outstanding,
                                "outstanding_amount": outstanding,
                                "payment_amount": flt(doc.grand_total) - outstanding,
                                "currency": doc.currency,
                                "remarks": "",
                            }
                        )
                    )
            else:
                # non-SO: biarkan error asli supaya tidak ada perilaku salah
                raise exc
        return results

    patched._ilife_pg_patched = True
    acc_utils.get_outstanding_invoices = patched


try:
    _patch_pg_get_outstanding_invoices()
except Exception:
    pass


def _patch_pg_force_index():
    """erpnext 15.128 memakai sintaks MySQL 'FORCE INDEX (...)'' di beberapa query
    laporan keuangan -> sintaks tidak valid di PostgreSQL. Strip secara transparan."""
    import re

    from frappe.database.database import Database

    if getattr(Database.sql, "_ilife_force_index_patched", False):
        return

    original_sql = Database.sql

    def sql(self, query, *args, **kwargs):
        if isinstance(query, str):
            if "FORCE INDEX" in query:
                query = re.sub(r"\s+FORCE\s+INDEX\s*\([^)]*\)", "", query, flags=re.IGNORECASE)
            # MySQL "LIMIT offset, count" -> PostgreSQL "LIMIT count OFFSET offset"
            m = re.search(r"(?i)\blimit\s+([^;]+)$", query.strip())
            if m and "," in m.group(1):
                parts = [p.strip() for p in m.group(1).split(",")]
                if len(parts) == 2:
                    query = query[:m.start()] + "LIMIT " + parts[1] + " OFFSET " + parts[0]
        return original_sql(self, query, *args, **kwargs)

    sql._ilife_force_index_patched = True
    Database.sql = sql


try:
    _patch_pg_force_index()
except Exception:
    pass


def _patch_pg_item_query():
    """erpnext 15.128 item_query memakai MySQL-isms (IF(), concat(), LIMIT x,y,
    `tabItem Barcode`) yang tidak jalan di PostgreSQL. Ganti dengan pencarian
    frappe.get_all yang menghasilkan bentuk data yang sama untuk desk link search."""
    import frappe as _frappe

    try:
        from erpnext.controllers import queries as eq
    except ImportError:
        return

    if getattr(eq.item_query, "_ilife_pg_patched", False):
        return

    _frappe.whitelist()(lambda fn: fn)(eq.item_query)  # pertahankan status whitelist fn lama bila ada

    @_frappe.whitelist()
    def item_query_pg(doctype="Item", txt="", searchfield="item_code", start=0,
                      page_len=20, filters=None, as_dict=False,
                      reference_doctype=None, ignore_user_permissions=False, **kwargs):
        import json as _json

        import frappe

        txt = (txt or "").strip()
        try:
            start = int(start or 0)
            page_len = int(page_len or 20)
        except (TypeError, ValueError):
            start, page_len = 0, 20
        if isinstance(filters, str):
            try:
                filters = _json.loads(filters or "{}")
            except Exception:
                filters = {}
        filters = filters or {}

        f = {"disabled": 0}
        for key in ("is_purchase_item", "is_sales_item", "has_variants", "maintain_stock"):
            if key in filters:
                f[key] = filters.get(key)

        or_filters = []
        if txt:
            like = f"%{txt}%"
            or_filters = [
                ["name", "like", like],
                ["item_name", "like", like],
                ["description", "like", like],
                ["item_group", "like", like],
            ]

        rows = frappe.get_all(
            "Item",
            filters=f,
            or_filters=or_filters,
            fields=["name", "item_name", "item_group", "description", "image", "stock_uom"],
            order_by="item_name asc",
            limit_start=start,
            limit_page_length=page_len,
        )

        out = []
        for it in rows:
            desc = it.description or ""
            if len(desc) > 40:
                desc = desc[:40] + "..."
            row = (it.name, it.item_name, it.item_group, desc)
            out.append(it if as_dict else row)
        return out

    item_query_pg._ilife_pg_patched = True
    eq.item_query = item_query_pg


try:
    _patch_pg_item_query()
except Exception:
    pass


def _patch_pg_sre_reserved_warehouses():
    """erpnext 15.128 + PostgreSQL: get_sre_reserved_warehouses_for_voucher memakai
    SELECT DISTINCT warehouse ... ORDER BY creation -> Postgres menolak
    ("for SELECT DISTINCT, ORDER BY expressions must appear in select list").
    Ini terpanggil saat Delivery Note punya referensi Sales Order Item, sehingga
    submit Delivery Note gagal. Patch: select creation ikut, dedupe di Python."""
    try:
        from erpnext.stock.doctype.stock_reservation_entry import (
            stock_reservation_entry as sre_mod,
        )
    except ImportError:
        return

    original = getattr(sre_mod, "get_sre_reserved_warehouses_for_voucher", None)
    if original is None or getattr(original, "_ilife_pg_patched", False):
        return

    def patched(voucher_type, voucher_no, voucher_detail_no=None):
        import frappe as _frappe

        sre = _frappe.qb.DocType("Stock Reservation Entry")
        query = (
            _frappe.qb.from_(sre)
            .select(sre.warehouse, sre.creation)
            .distinct()
            .where(
                (sre.docstatus == 1)
                & (sre.voucher_type == voucher_type)
                & (sre.voucher_no == voucher_no)
                & (sre.status.notin(["Delivered", "Cancelled"]))
            )
            .orderby(sre.creation)
        )
        if voucher_detail_no:
            query = query.where(sre.voucher_detail_no == voucher_detail_no)

        rows = query.run(as_list=True) or []
        out = []
        for warehouse, _creation in rows:
            if warehouse and warehouse not in out:
                out.append(warehouse)
        return out

    patched._ilife_pg_patched = True
    sre_mod.get_sre_reserved_warehouses_for_voucher = patched


try:
    _patch_pg_sre_reserved_warehouses()
except Exception:
    pass
