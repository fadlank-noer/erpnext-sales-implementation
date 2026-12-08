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
from frappe.utils import add_days, add_months, now_datetime, today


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
    """Submit quotation (signed) lalu buat + submit Sales Order dari quotation.
    Payment Schedule (cicilan) ikut dari payment_terms_template."""
    from erpnext.selling.doctype.quotation.quotation import make_sales_order

    quotation = frappe.get_doc("Quotation", quotation_name)
    if quotation.docstatus != 0:
        frappe.throw("Quotation already submitted")

    customer = ensure_customer_for_quotation(quotation)

    with _ignore_permissions():
        so = get_mapped_sales_order(quotation_name)
        so.customer = customer
        so.transaction_date = today()
        so.delivery_date = add_days(today(), 7)
        so.ilife_include_subscription = quotation.ilife_include_subscription
        so.ilife_quotation = quotation_name
        for item_row in so.items:
            item_row.delivery_date = add_days(today(), 7)
        so.insert(ignore_permissions=True)
        so.submit()

    # quotation ikut di-submit (docstatus 1) -> status Ordered via link SO
    quotation.reload()
    quotation.submit()

    # subscription on-demand langsung ter-link ke Customer account sejak signing
    if so.ilife_include_subscription:
        create_subscription_for_so(so.name)
    return so.name


def get_mapped_sales_order(quotation_name: str):
    from frappe.model.mapper import get_mapped_doc

    return get_mapped_doc(
        "Quotation",
        quotation_name,
        {
            "Quotation": {
                "doctype": "Sales Order",
                "field_map": {"order_type": "order_type"},
                "validation": {"docstatus": ["=", 0]},
            },
            "Quotation Item": {
                "doctype": "Sales Order Item",
                "field_map": {"parent": "prevdoc_docname"},
            },
        },
        target_doc=None,
    )


def get_so_for_quotation(quotation_name: str):
    so_name = frappe.db.get_value("Sales Order", {"ilife_quotation": quotation_name}, "name")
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
    """PAID -> Delivery: draft Delivery Note dari Sales Order (stock movement)."""
    from frappe.model.mapper import get_mapped_doc

    if frappe.db.exists(
        "Delivery Note Item", {"against_sales_order": so_name, "docstatus": 0}
    ):
        return frappe.db.get_value(
            "Delivery Note Item", {"against_sales_order": so_name, "docstatus": 0}, "parent"
        )
    with _ignore_permissions():
        dn = get_mapped_doc(
            "Sales Order",
            so_name,
            {
                "Sales Order": {"doctype": "Delivery Note", "validation": {"docstatus": ["=", 1]}},
                "Sales Order Item": {"doctype": "Delivery Note Item"},
            },
        )
        dn.insert(ignore_permissions=True)
    # mapper tidak mengisi against_sales_order -> simpan referensi di SO
    frappe.db.set_value("Sales Order", so_name, "ilife_delivery_note", dn.name)
    return dn.name


def submit_dn(dn_name: str):
    """Deliver complete (ERPNext) -> Done + aktifkan Subscription bila dipilih."""
    dn = frappe.get_doc("Delivery Note", dn_name)
    if dn.docstatus == 0:
        with _ignore_permissions():
            dn.submit()
    so_name = frappe.db.get_value("Sales Order", {"ilife_delivery_note": dn_name}, "name")
    if so_name:
        include_subscription = frappe.db.get_value(
            "Sales Order", so_name, "ilife_include_subscription"
        )
        if include_subscription:
            create_subscription_for_so(so_name)


# ------------------------------------------------------------------ subscription
def create_subscription_for_so(so_name: str):
    """Layanan servis filter on-demand (Rp1.5jt/tahun) via native Subscription
    + Subscription Plan (invoice rekurring tahunan)."""
    so = frappe.get_doc("Sales Order", so_name)
    from ilife_orders.ilife.install import seed_subscription_plan

    seed_subscription_plan()
    existing = frappe.get_all(
        "Subscription",
        filters={"party_type": "Customer", "party": so.customer, "company": so.company},
        pluck="name",
    )
    if existing:
        return
    frappe.get_doc(
        {
            "doctype": "Subscription",
            "party_type": "Customer",
            "party": so.customer,
            "company": so.company,
            "plans": [{"plan": "i-Life Servis Filter On-Demand", "qty": 1}],
            "start_date": today(),
            "end_date": add_months(today(), 12),
        }
    ).insert(ignore_permissions=True)


# ------------------------------------------------------------------ tokens
def new_sign_token() -> tuple[str, datetime]:
    return secrets.token_hex(24), now_datetime() + timedelta(days=3)
