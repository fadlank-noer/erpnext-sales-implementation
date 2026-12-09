"""API untuk sales rep di ERPNext desk (butuh login).

Alur: customer ajukan konsultasi (Lead + Opportunity) -> sales rep buat Quotation
native dari Opportunity -> rep klik "Generate Link Tanda Tangan" (endpoint ini) ->
customer tanda tangan via <storefront>/sign/<token> (sisanya otomatis).
"""

import secrets
from datetime import timedelta

import frappe
from frappe.utils import now_datetime

from ilife_orders.ilife.utils import agreement_expiry_days, get_storefront_url, sign_page_url


@frappe.whitelist()
def make_sign_link(quotation_name: str, regenerate: int = 1):
    """Sales rep: generate link tanda tangan utk quotation draft.

    regenerate=1 (default) -> token acak BARU setiap klik (link lama tidak berlaku).
    regenerate=0            -> pakai token yang sudah ada bila masih valid.

    Link yang disimpan sudah absolut (storefront Next.js) sehingga bisa langsung
    di-copy dari form/list ERPNext dan dikirim ke customer.
    """
    frappe.only_for(("System Manager", "Sales User"))

    quotation = frappe.get_doc("Quotation", quotation_name)
    if quotation.docstatus == 2:
        frappe.throw("Quotation sudah dibatalkan")
    if not quotation.items:
        frappe.throw("Tambahkan item penawaran terlebih dahulu")
    if quotation.docstatus == 1 and quotation.get("ilife_signature"):
        frappe.throw("Quotation sudah ditandatangani customer")

    opportunity_name = _resolve_opportunity(quotation)
    if opportunity_name and quotation.get("ilife_opportunity") != opportunity_name:
        frappe.db.set_value(
            "Quotation",
            quotation.name,
            "ilife_opportunity",
            opportunity_name,
            update_modified=False,
        )

    opp = frappe.db.get_value(
        "Opportunity",
        opportunity_name,
        ["ilife_email", "ilife_customer_name"],
        as_dict=True,
    ) if opportunity_name else None

    email, customer_name = quotation.get("ilife_email") or "", quotation.get("ilife_customer_name") or ""
    if opp:
        email = email or opp.ilife_email or ""
        customer_name = customer_name or opp.ilife_customer_name or ""
    if not email:
        if quotation.quotation_to == "Lead" and quotation.party_name:
            email = frappe.db.get_value("Lead", quotation.party_name, "email_id") or ""
        elif quotation.quotation_to == "Opportunity" and quotation.party_name:
            email = frappe.db.get_value("Opportunity", quotation.party_name, "ilife_email") or ""
    if not email:
        frappe.throw("Email customer tidak ditemukan pada Lead/Opportunity")
    if not customer_name:
        customer_name = (
            frappe.db.get_value("Lead", quotation.party_name, "lead_name")
            if quotation.quotation_to == "Lead"
            else None
        ) or quotation.party_name

    existing_token = (quotation.get("ilife_sign_token") or "").strip()
    use_existing = (
        not int(regenerate)
        and existing_token
        and quotation.get("ilife_token_expiry")
        and quotation.ilife_token_expiry > now_datetime()
        and quotation.get("ilife_signature") is None
    )

    if use_existing:
        token = existing_token
        expiry = quotation.ilife_token_expiry
    else:
        token = secrets.token_urlsafe(24)
        expiry = now_datetime() + timedelta(days=agreement_expiry_days())

    sign_url = sign_page_url(token)
    values = {
        "ilife_sign_token": token,
        "ilife_token_expiry": expiry,
        "ilife_sign_url": sign_url,
        "ilife_email": email.strip().lower(),
        "ilife_customer_name": customer_name,
    }
    if not quotation.get("ilife_signature"):
        # link baru/aktif -> customer masih menunggu tanda tangan
        values["ilife_flow_status"] = "Menunggu Tanda Tangan"
    frappe.db.set_value("Quotation", quotation.name, values, update_modified=False)
    frappe.db.commit()

    return {
        "sign_url": sign_url,
        "sign_token": token,
        "sign_expiry": str(expiry),
        "email": email,
        "customer_name": customer_name,
        "storefront": get_storefront_url(),
    }


@frappe.whitelist()
def get_sign_link(quotation_name: str):
    """Ambil link tanda tangan yang sudah ada (utk tombol "Salin Link")."""
    frappe.only_for(("System Manager", "Sales User"))
    quotation = frappe.get_doc("Quotation", quotation_name)
    token = (quotation.get("ilife_sign_token") or "").strip()
    if not token:
        return {"sign_url": "", "sign_token": "", "sign_expiry": "", "exists": False}
    sign_url = sign_page_url(token)
    if quotation.get("ilife_sign_url") != sign_url:
        frappe.db.set_value("Quotation", quotation.name, "ilife_sign_url", sign_url, update_modified=False)
        frappe.db.commit()
    return {
        "sign_url": sign_url,
        "sign_token": token,
        "sign_expiry": str(quotation.get("ilife_token_expiry") or ""),
        "exists": True,
    }


def _resolve_opportunity(quotation) -> str | None:
    """Cari Opportunity dari quotation (custom field / quotation_to / via Lead)."""
    if quotation.get("ilife_opportunity"):
        return quotation.ilife_opportunity
    if quotation.quotation_to == "Opportunity":
        return quotation.party_name
    if quotation.quotation_to == "Lead":
        lead = quotation.party_name
        opp = frappe.get_all(
            "Opportunity",
            filters={"opportunity_from": "Lead", "party_name": lead, "status": ("!=", "Closed")},
            order_by="creation desc",
            limit_page_length=1,
            pluck="name",
        )
        return opp[0] if opp else None
    return None


@frappe.whitelist()
def create_quotation_from_opportunity(opportunity_name: str):
    """Sales rep sekali klik dari Opportunity: buat Quotation (dengan skema cicilan
    dari pilihan customer) + generate sign link sekaligus."""
    frappe.only_for(("System Manager", "Sales User"))
    from ilife_orders.ilife import erp

    opp = frappe.get_doc("Opportunity", opportunity_name)
    item_code = opp.ilife_product_code
    if not item_code or not frappe.db.exists("Item", item_code):
        frappe.throw("Produk pada opportunity tidak valid")

    is_subscription_item = (
        frappe.db.get_value("Item", item_code, "ilife_product_type") == "Subscription"
    )
    purchase_type = "Subscription" if is_subscription_item else opp.ilife_purchase_type

    if purchase_type == "Subscription":
        # layanan langganan: satu harga per 12 bulan, tanpa payment schedule cicilan
        total = (
            frappe.db.get_value("Item", item_code, "ilife_subscription_price")
            or frappe.db.get_value(
                "Item Price", {"item_code": item_code, "price_list": "Standard Selling"}, "price_list_rate"
            )
            or 0
        )
        template = None
        include_subscription = 1
    elif purchase_type == "Cicilan":
        plan = next(
            (
                p
                for p in frappe.get_all(
                    "ILF Installment Plan",
                    filters={"parenttype": "Item", "parent": item_code},
                    fields=["tenure_years", "down_payment", "monthly_amount"],
                )
                if str(p.tenure_years) == str(opp.ilife_tenure)
            ),
            None,
        )
        if not plan:
            frappe.throw("Plan cicilan tidak ditemukan")
        total = plan.down_payment + plan.monthly_amount * int(opp.ilife_tenure) * 12
        template = f"i-Life Cicilan {opp.ilife_tenure} Tahun ({item_code})"
        # add-on subscription dihapus dari alur; hanya produk layanan yang langganan
        include_subscription = 0
    else:
        total = (
            frappe.db.get_value(
                "Item Price", {"item_code": item_code, "price_list": "Standard Selling"}, "price_list_rate"
            )
            or 0
        )
        template = None
        include_subscription = 0

    delivery_date = frappe.utils.add_days(frappe.utils.now_datetime().date(), 7)
    quotation = frappe.get_doc(
        {
            "doctype": "Quotation",
            "quotation_to": "Lead",
            "party_name": opp.party_name,
            "company": erp.get_default_company(),
            "transaction_date": frappe.utils.now_datetime().date(),
            "order_type": "Sales",
            "payment_terms_template": template,
            "items": [{"item_code": item_code, "qty": 1, "rate": total, "delivery_date": delivery_date}],
            "ilife_opportunity": opp.name,
            "ilife_purchase_type": purchase_type,
            "ilife_tenure": opp.ilife_tenure if purchase_type == "Cicilan" else None,
            "ilife_include_subscription": include_subscription,
            "ilife_consultation_note": opp.ilife_consultation_note,
            "ilife_email": opp.ilife_email,
            "ilife_customer_name": opp.ilife_customer_name,
            "ilife_flow_status": "Menunggu Tanda Tangan",
        }
    )
    quotation.insert(ignore_permissions=True)
    result = make_sign_link(quotation.name)
    return {"quotation": quotation.name, "purchase_type": purchase_type, **result}


@frappe.whitelist()
def check_payment_status(sales_order: str = "", quotation: str = ""):
    """Sales rep: tombol "Cek Status Midtrans" (tanpa webhook)."""
    frappe.only_for(("System Manager", "Sales User"))
    so_name = sales_order or (
        frappe.db.get_value(
            "Sales Order", {"ilife_quotation": quotation, "docstatus": ["<", 2]}, "name"
        )
        if quotation
        else None
    )
    if not so_name:
        frappe.throw("Sales Order tidak ditemukan")
    from ilife_orders.ilife.api.public import _check_so_payment

    return _check_so_payment(so_name)


@frappe.whitelist()
def mark_order_done(sales_order: str = "", quotation: str = ""):
    """Sales rep: selesaikan order tanpa Delivery Note (order langganan/layanan).

    Status customer langsung menjadi Done sehingga tidak menggantung di Paid.
    """
    frappe.only_for(("System Manager", "Sales User"))
    so_name = sales_order or (
        frappe.db.get_value(
            "Sales Order", {"ilife_quotation": quotation, "docstatus": ["<", 2]}, "name"
        )
        if quotation
        else None
    )
    if not so_name:
        frappe.throw("Sales Order tidak ditemukan")
    from ilife_orders.ilife import erp

    result = erp.mark_order_done(so_name)
    if quotation:
        result["quotation"] = quotation
    return result


def _resolve_so_name(sales_order: str = "", quotation: str = "") -> str:
    so_name = sales_order or (
        frappe.db.get_value(
            "Sales Order", {"ilife_quotation": quotation, "docstatus": ["<", 2]}, "name"
        )
        if quotation
        else None
    )
    if not so_name:
        frappe.throw("Sales Order tidak ditemukan")
    return so_name


@frappe.whitelist()
def start_delivery(sales_order: str = "", quotation: str = ""):
    """Sales rep: buat draft Delivery Note dari Sales Order yang sudah dibayar."""
    frappe.only_for(("System Manager", "Sales User", "Stock User"))
    from ilife_orders.ilife import erp

    so_name = _resolve_so_name(sales_order, quotation)
    so = frappe.get_doc("Sales Order", so_name)
    if so.docstatus != 1:
        frappe.throw("Sales Order harus sudah di-submit")
    paid = float(so.get("advance_paid") or 0) > 0 or (
        frappe.db.get_value("Sales Order", so_name, "ilife_payment_status") or ""
    ) in {"Lunas", "Paid", "Settlement", "Capture", "Mock"}
    if not paid:
        frappe.throw("Order belum dibayar. Selesaikan pembayaran / cek status Midtrans dulu.")
    if so.get("is_subscription"):
        frappe.throw("Order subscription tidak memakai Delivery Note. Gunakan Selesaikan Pesanan (Done).")

    dn = erp.create_dn_draft(so_name)
    frappe.db.commit()
    return {"sales_order": so_name, "delivery_note": dn}


@frappe.whitelist()
def complete_delivery(sales_order: str = "", delivery_note: str = ""):
    """Sales rep: submit Delivery Note (deliver complete) -> order Done."""
    frappe.only_for(("System Manager", "Sales User", "Stock User"))
    from ilife_orders.ilife import erp

    so_name = _resolve_so_name(sales_order, "")
    dn = delivery_note or frappe.db.get_value("Sales Order", so_name, "ilife_delivery_note")
    if not dn:
        frappe.throw("Delivery Note belum dibuat. Klik 'Mulai Pengiriman' dulu.")
    if not frappe.db.exists("Delivery Note", dn):
        frappe.throw(f"Delivery Note {dn} tidak ditemukan")
    erp.submit_dn(dn)
    frappe.db.commit()
    so = frappe.get_doc("Sales Order", so_name)
    return {
        "sales_order": so_name,
        "delivery_note": dn,
        "so_status": so.status,
        "per_delivered": float(so.per_delivered or 0),
    }
