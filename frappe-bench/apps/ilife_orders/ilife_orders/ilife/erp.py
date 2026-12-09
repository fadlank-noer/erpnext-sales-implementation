"""Operasi native ERPNext untuk flow i-Life.

Custom app hanya meng-orchestrate dokumen native:
    Lead + Quotation  (quote & signing, custom fields utk token/signature)
    Sales Order       (Payment Schedule = jadwal cicilan native)
    Payment Request   (bon pre-payment + snap token Midtrans)
    Payment Entry     (pemasukan, dibuat otomatis saat settlement)
    Delivery Note     (stock movement; deliver complete -> Done)
    Subscription      (layanan servis filter on-demand, tahunan)
"""

import secrets
from contextlib import contextmanager
from datetime import datetime, timedelta

import frappe
from frappe.utils import add_days, add_months, getdate, now_datetime, today


@contextmanager
def _ignore_permissions():
    old_flags = frappe.flags.ignore_permissions
    old_user = frappe.session.user
    frappe.flags.ignore_permissions = True
    frappe.set_user("Administrator")
    try:
        yield
    finally:
        frappe.set_user(old_user)
        frappe.flags.ignore_permissions = old_flags


def get_default_company() -> str:
    name = frappe.db.get_value("Company", {}, "name", order_by="creation asc")
    if not name:
        frappe.throw("No ERPNext Company found. Please complete ERPNext setup first.")
    return name


def _ensure_tree(doctype: str, name_field: str, root: str, leaf: str, parent_field: str):
    """Pastikan ada root (group) + leaf (non-group). Fresh container install
    melewati patch erpnext sehingga master data standar bisa belum ada."""
    if not frappe.db.exists(doctype, root):
        frappe.get_doc(
            {**{"doctype": doctype, name_field: root, "is_group": 1}, "name": root}
        ).insert(ignore_permissions=True)
    if not frappe.db.exists(doctype, leaf):
        frappe.get_doc(
            {
                "doctype": doctype,
                name_field: leaf,
                "is_group": 0,
                parent_field: root,
                "name": leaf,
            }
        ).insert(ignore_permissions=True)


# ------------------------------------------------------------------ customer
def ensure_customer_for_quotation(quotation) -> str:
    """Buat ERPNext Customer dari data quotation (idempotent by customer_name).
    Tidak bergantung baris Lead — party_name bisa di-rewrite oleh ERPNext saat
    Customer dibuat dari Lead."""
    existing = frappe.db.get_value(
        "Customer", {"customer_name": quotation.ilife_customer_name}
    )
    if existing:
        return existing
    customer_group = (
        frappe.db.get_value("Customer Group", {"is_group": 0}, "name", order_by="creation asc")
        or "Individual"
    )
    territory = (
        frappe.db.get_value("Territory", {"is_group": 0}, "name", order_by="creation asc")
        or "Indonesia"
    )
    doc = frappe.get_doc(
        {
            "doctype": "Customer",
            "customer_name": quotation.ilife_customer_name,
            "customer_type": "Individual",
            "customer_group": customer_group,
            "territory": territory,
        }
    )
    doc.insert(ignore_permissions=True)
    return doc.name


# ------------------------------------------------------------------ quotation -> SO
def sign_quotation(quotation_name: str) -> str:
    """Alias lama: pastikan quotation ditandatangani + Sales Order terbentuk."""
    return ensure_sales_order_for_quotation(quotation_name)


def ensure_sales_order_for_quotation(quotation_name: str) -> str:
    """Idempotent: buat + submit Sales Order dari quotation bila belum ada.

    Dipakai dua jalur: (a) customer selesai e-sign, (b) customer klik bayar
    padahal Sales Order belum sempat dibuat (quotation sudah di-submit manual
    dari desk). Tanpa ini, pembayaran gagal dengan "Sales Order not found".
    """
    quotation = frappe.get_doc("Quotation", quotation_name)
    if quotation.docstatus == 2:
        frappe.throw("Quotation sudah dibatalkan, tidak bisa membuat Sales Order")

    existing = get_so_for_quotation(quotation_name)
    if existing:
        return existing.name

    customer = ensure_customer_for_quotation(quotation)
    quotation_has_subscription_item = any(
        is_subscription_item(row.item_code) for row in (quotation.items or [])
    )
    is_subscription_order = bool(
        quotation.get("ilife_purchase_type") == "Subscription"
        or quotation.get("ilife_include_subscription")
        or quotation_has_subscription_item
    )

    with _ignore_permissions():
        so = get_mapped_sales_order(quotation_name, quotation.docstatus)
        so.customer = customer
        so.customer_name = quotation.ilife_customer_name or quotation.party_name
        so.transaction_date = today()
        so.delivery_date = add_days(today(), 7)
        # penanda order: pembelian produk (Beli Putus / Cicilan) vs langganan
        so.set("is_subscription", 1 if is_subscription_order else 0)
        so.set("ilife_purchase_type", quotation.get("ilife_purchase_type"))
        so.set("ilife_tenure", quotation.get("ilife_tenure"))
        so.ilife_quotation = quotation_name
        for item_row in so.items:
            item_row.delivery_date = add_days(today(), 7)
        so.insert(ignore_permissions=True)
        so.submit()

    # quotation draft ikut di-submit (docstatus 1) -> status Ordered via link SO
    if quotation.docstatus == 0:
        quotation.reload()
        quotation.submit()

    # NOTE: membership/Subscription TIDAK dibuat di sini. Subscription aktif
    # setelah pembayaran (lihat create_payment_entry_settled) supaya customer
    # baru mendapat akses setelah bayar.
    return so.name


def get_mapped_sales_order(quotation_name: str, quotation_docstatus: int = 0):
    from frappe.model.mapper import get_mapped_doc

    return get_mapped_doc(
        "Quotation",
        quotation_name,
        {
            "Quotation": {
                "doctype": "Sales Order",
                "field_map": {"order_type": "order_type"},
                "validation": {"docstatus": ["=", quotation_docstatus]},
            },
            "Quotation Item": {
                "doctype": "Sales Order Item",
                "field_map": {"parent": "prevdoc_docname"},
            },
        },
        target_doc=None,
    )


def get_so_for_quotation(quotation_name: str):
    so_name = frappe.db.get_value(
        "Sales Order",
        {"ilife_quotation": quotation_name, "docstatus": ["<", 2]},
        "name",
    )
    return frappe.get_doc("Sales Order", so_name) if so_name else None


# ------------------------------------------------------------------ payment
def create_payment_request_for_dp(so) -> str:
    """Payment Request (bon pre-payment) utk Down Payment / harga Beli Putus.
    Amount di-set eksplisit (DP utk cicilan, full utk beli putus)."""
    import hashlib

    existing = frappe.db.get_value(
        "Payment Request",
        {"reference_doctype": "Sales Order", "reference_name": so.name, "docstatus": ["<", 2]},
        ["name", "status", "grand_total"],
        as_dict=True,
    )
    if existing:
        pr = frappe.get_doc("Payment Request", existing.name)
        if getattr(pr, "ilife_snap_token", None):
            return pr.name  # sudah punya token - reuse
    else:
        amount = get_dp_amount(so)
        pr = frappe.get_doc(
            {
                "doctype": "Payment Request",
                "payment_request_type": "Inward",
                "reference_doctype": "Sales Order",
                "reference_name": so.name,
                "party_type": "Customer",
                "party": so.customer,
                "mode_of_payment": "Midtrans",
                "grand_total": amount,
                "mute_emails": 1,
                "print_format": "Standard",
            }
        )
        with _ignore_permissions():
            pr.insert(ignore_permissions=True)

    amount = get_dp_amount(so)
    midtrans_order_id = f"{so.name}-{hashlib.md5(pr.name.encode()).hexdigest()[:8].upper()}"
    for field, value in (
        ("grand_total", amount),
        ("outstanding_amount", amount),
        ("ilife_gross_amount", amount),
        ("ilife_midtrans_order_id", midtrans_order_id),
        ("status", "Requested"),
        ("payment_url", ""),
    ):
        pr.db_set(field, value)
    frappe.db.commit()
    return pr.name


def get_dp_amount(so) -> float:
    """DP utk cicilan (baris schedule pertama), atau grand total utk beli putus."""
    schedule = so.get("payment_schedule") or []
    if schedule and float(schedule[0].payment_amount or 0) > 0:
        return float(schedule[0].payment_amount)
    return float(so.grand_total or 0)


def is_subscription_item(item_code: str) -> bool:
    """True bila Item adalah layanan subscription (bukan produk fisik)."""
    if not item_code:
        return False
    return (
        frappe.db.get_value("Item", item_code, "ilife_product_type") == "Subscription"
    )


def so_includes_subscription(so) -> bool:
    """Order berhak membership: ditandai is_subscription, ATAU item-nya memang
    item subscription (mis. layanan servis filter)."""
    if so.get("is_subscription") or so.get("ilife_include_subscription"):  # yang kedua legacy
        return True
    return any(is_subscription_item(row.item_code) for row in (so.get("items") or []))


def create_payment_entry_settled(so_name: str, amount: float, mode: str = "Settlement", ref_no: str = ""):
    """Payment Entry (pemasukan via Accounting) + tandai PR paid + quotation Lunas."""
    from ilife_orders.ilife.install import get_payment_accounts

    so = frappe.get_doc("Sales Order", so_name)
    pr_name = frappe.db.get_value(
        "Payment Request",
        {"reference_doctype": "Sales Order", "reference_name": so_name, "docstatus": ["<", 2]},
        "name",
    )
    pr_status = frappe.db.get_value("Payment Request", pr_name, "status") if pr_name else None
    if pr_status == "Paid" or float(so.advance_paid or 0) >= float(amount):
        # idempotent: pembayaran ini sudah pernah diproses (webhook / klik ganda)
        return None

    abbr = frappe.db.get_value("Company", so.company, "abbr")
    settlement, receivable = get_payment_accounts(so.company, abbr)
    pe = frappe.get_doc(
        {
            "doctype": "Payment Entry",
            "payment_type": "Receive",
            "party_type": "Customer",
            "party": so.customer,
            "mode_of_payment": "Midtrans",
            "reference_no": ref_no or so_name,
            "reference_date": today(),
            "paid_from": receivable,
            "paid_to": settlement,
            "paid_amount": amount,
            "received_amount": amount,
            # catatan: tanpa "references" - reconcile manual di bawah
            # (erpnext 15.128 + postgres: jalur outstanding invoices rusak)
        }
    )
    with _ignore_permissions():
        pe.insert(ignore_permissions=True)
        pe.submit()

    if pr_name:
        frappe.db.set_value("Payment Request", pr_name, "status", "Paid")
    _set_flow_status(so.ilife_quotation, "Lunas")
    # reconcile manual ke Sales Order: advance_paid + tandai baris schedule terbayar
    new_advance = float(so.advance_paid or 0) + float(amount)
    frappe.db.set_value("Sales Order", so_name, "advance_paid", new_advance)
    remaining = float(amount)
    for row in so.get("payment_schedule") or []:
        if remaining <= 0:
            break
        due = float(row.payment_amount or 0) - float(row.paid_amount or 0)
        if due > 0:
            paid_now = min(remaining, due)
            frappe.db.set_value(
                "Payment Schedule", row.name, "paid_amount", float(row.paid_amount or 0) + paid_now
            )
            remaining -= paid_now

    # membership/subscription aktif SETELAH pembayaran diterima
    if so_includes_subscription(so):
        create_subscription_for_so(so_name)
    return pe.name


def _set_flow_status(quotation_name: str, status: str):
    so_name = frappe.db.get_value("Sales Order", {"ilife_quotation": quotation_name}, "name")
    if so_name:
        frappe.db.set_value("Sales Order", so_name, "ilife_payment_status", status)
    frappe.db.set_value(
        "Quotation", quotation_name, "ilife_flow_status", status
    )


# ------------------------------------------------------------------ delivery
def create_dn_draft(so_name: str) -> str:
    """PAID -> Delivery: draft Delivery Note dari Sales Order."""
    from frappe.model.mapper import get_mapped_doc

    if frappe.db.exists(
        "Delivery Note Item", {"against_sales_order": so_name, "docstatus": 0}
    ):
        return frappe.db.get_value(
            "Delivery Note Item", {"against_sales_order": so_name, "docstatus": 0}, "parent"
        )
    so = frappe.get_doc("Sales Order", so_name)
    so_items = {row.item_code: row for row in so.items}
    with _ignore_permissions():
        dn = get_mapped_doc(
            "Sales Order",
            so_name,
            {
                "Sales Order": {"doctype": "Delivery Note", "validation": {"docstatus": ["=", 1]}},
                "Sales Order Item": {"doctype": "Delivery Note Item"},
            },
        )
        # mapper tidak mengisi referensi baris SO -> isi manual supaya saat DN
        # di-submit ERPNext menghitung per_delivered & status SO dengan benar.
        for row in dn.items:
            so_item = so_items.get(row.item_code)
            if so_item:
                row.against_sales_order = so.name
                row.so_detail = so_item.name
                row.warehouse = row.warehouse or so_item.warehouse
        dn.insert(ignore_permissions=True)
    frappe.db.set_value("Sales Order", so_name, "ilife_delivery_note", dn.name)
    return dn.name


def submit_dn(dn_name: str):
    """Deliver complete (ERPNext) -> Done. Membership sudah dibuat saat bayar."""
    dn = frappe.get_doc("Delivery Note", dn_name)
    if dn.docstatus == 0:
        with _ignore_permissions():
            dn.submit()
    so_name = frappe.db.get_value("Sales Order", {"ilife_delivery_note": dn_name}, "name")
    if so_name:
        so = frappe.get_doc("Sales Order", so_name)
        # deliver complete = order selesai (dipakai timeline customer)
        frappe.db.set_value("Sales Order", so_name, "ilife_done", 1)
        if so.get("ilife_quotation"):
            frappe.db.set_value("Quotation", so.ilife_quotation, "ilife_flow_status", "Selesai")
        # safety net: pastikan membership ada (idempotent)
        if so_includes_subscription(so):
            create_subscription_for_so(so_name)
        frappe.db.commit()


def mark_order_done(so_name: str) -> dict:
    """Tandai order selesai tanpa Delivery Note — untuk order langganan/layanan
    (item non-stock) yang tidak punya proses pengiriman. Status customer
    langsung menjadi Done. Idempotent."""
    so = frappe.get_doc("Sales Order", so_name)
    if so.docstatus != 1:
        frappe.throw("Sales Order harus sudah di-submit")

    payment_status = frappe.db.get_value("Sales Order", so.name, "ilife_payment_status")
    paid = (
        float(so.get("advance_paid") or 0) > 0
        or (payment_status or "") in {"Lunas", "Paid", "Settlement", "Capture", "Mock"}
    )
    if not paid:
        frappe.throw("Order belum dibayar. Selesaikan pembayaran / cek status Midtrans dulu.")

    frappe.db.set_value("Sales Order", so.name, "ilife_done", 1)
    if so.get("ilife_quotation"):
        frappe.db.set_value("Quotation", so.ilife_quotation, "ilife_flow_status", "Selesai")
    # membership: pastikan sudah aktif
    if so_includes_subscription(so):
        create_subscription_for_so(so.name)
    frappe.db.commit()
    return {
        "sales_order": so.name,
        "done": True,
        "subscription": subscription_for_so(so.name),
    }


# ------------------------------------------------------------------ subscription
SUBSCRIPTION_PLAN = "i-Life Servis Filter On-Demand"


def create_subscription_for_so(so_name: str):
    """Aktifkan membership: native Subscription (Subscription Plan i-Life) yang
    di-link ke Sales Order. Dipanggil SETELAH pembayaran lunas. Idempotent."""
    from ilife_orders.ilife.install import seed_subscription_plan

    so = frappe.get_doc("Sales Order", so_name)

    existing = frappe.db.get_value(
        "Subscription", {"ilife_sales_order": so_name}, "name"
    )
    if existing:
        _link_subscription_to_so(so_name, existing)
        return existing

    seed_subscription_plan()

    start = today()
    # validasi ERPNext: end_date harus SETELAH satu siklus billing (12 bulan).
    end = add_days(add_months(start, 12), 1)
    sub = frappe.get_doc(
        {
            "doctype": "Subscription",
            "party_type": "Customer",
            "party": so.customer,
            "company": so.company,
            "plans": [{"plan": SUBSCRIPTION_PLAN, "qty": 1}],
            "start_date": start,
            "end_date": end,
            "generate_invoice_at": "Beginning of the current subscription period",
            "ilife_sales_order": so_name,
        }
    )
    with _ignore_permissions():
        sub.insert(ignore_permissions=True)
    _link_subscription_to_so(so_name, sub.name)
    return sub.name


def _link_subscription_to_so(so_name: str, subscription_name: str):
    """Simpan relasi dua arah SO <-> Subscription (kalau custom field sudah ada)."""
    if frappe.db.has_column("Sales Order", "ilife_subscription"):
        frappe.db.set_value("Sales Order", so_name, "ilife_subscription", subscription_name)
    if frappe.db.has_column("Subscription", "ilife_sales_order"):
        frappe.db.set_value("Subscription", subscription_name, "ilife_sales_order", so_name)


def subscription_for_so(so_name: str) -> dict | None:
    """Ringkasan membership utk status customer (card subscription)."""
    if not so_name or not frappe.db.has_column("Subscription", "ilife_sales_order"):
        return None
    sub_name = frappe.db.get_value("Subscription", {"ilife_sales_order": so_name}, "name")
    if not sub_name:
        return None
    sub = frappe.get_doc("Subscription", sub_name)
    plans = [
        {
            "plan": row.plan,
            "qty": row.qty,
            "cost": float(row.get("cost") or 0)
            or float(frappe.db.get_value("Subscription Plan", row.plan, "cost") or 0),
        }
        for row in (sub.get("plans") or [])
    ]
    item_names = {
        p["plan"]: frappe.db.get_value("Subscription Plan", p["plan"], "item") for p in plans
    }
    days_left = None
    if sub.end_date:
        days_left = (getdate(sub.end_date) - getdate(today())).days
    return {
        "name": sub.name,
        "plan": plans[0]["plan"] if plans else None,
        "plans": plans,
        "items": [
            {
                "plan": p["plan"],
                "item": item_names.get(p["plan"]),
                "item_name": frappe.db.get_value("Item", item_names.get(p["plan"]), "item_name")
                if item_names.get(p["plan"])
                else None,
                "cost": p["cost"],
            }
            for p in plans
        ],
        "status": sub.status,
        "start_date": str(sub.start_date or ""),
        "end_date": str(sub.end_date or ""),
        "days_remaining": days_left,
        "annual_price": sum(p["cost"] for p in plans),
        "sales_order": so_name,
        "company": sub.company,
    }


# ------------------------------------------------------------------ tokens
def new_sign_token() -> tuple[str, datetime]:
    return secrets.token_hex(24), now_datetime() + timedelta(days=3)
