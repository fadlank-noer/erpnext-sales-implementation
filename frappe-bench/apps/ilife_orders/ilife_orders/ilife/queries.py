"""PostgreSQL-safe item search untuk link search di desk.

Menggantikan erpnext.controllers.queries.item_query (memakai IF(), concat(),
LIMIT x,y dan `tabItem Barcode` yang tidak kompatibel dengan PostgreSQL 15.128).
Dipasang lewat hooks.standard_queries — desk akan memakai query ini untuk
semua Link field ke Item.
"""

import frappe


@frappe.whitelist()


def item_query(doctype="Item", txt="", searchfield="item_code", start=0,
               page_len=20, filters=None, reference_doctype=None,
               ignore_user_permissions=False, as_dict=False, **kwargs):
    txt = (txt or "").strip()
    try:
        start = int(start or 0)
        page_len = int(page_len or 20)
    except (TypeError, ValueError):
        start, page_len = 0, 20

    if isinstance(filters, str):
        import json as _json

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
        out.append(
            {
                "name": it.name,
                "item_code": it.name,
                "value": it.name,
                "item_name": it.item_name,
                "item_group": it.item_group,
                "description": desc,
                "image": it.image,
                "stock_uom": it.stock_uom,
            }
        )
    return out
