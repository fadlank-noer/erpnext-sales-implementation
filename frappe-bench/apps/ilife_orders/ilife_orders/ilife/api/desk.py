"""API untuk sales rep di ERPNext desk (butuh login).

Alur: customer ajukan konsultasi (Lead + Opportunity) -> sales rep buat Quotation
native dari Opportunity -> rep klik "Buat Link Tanda Tangan" (endpoint ini) ->
customer tanda tangan via /sign/<token> (sisanya otomatis).
"""

import secrets
from datetime import timedelta

import frappe
from frappe.utils import now_datetime

from ilife_orders.ilife.utils import agreement_expiry_days


@frappe.whitelist()
def make_sign_link(quotation_name: str):
    """Sales rep: generate sign link utk quotation draft.
    Mengisi token + email/customer name (dari Lead/Opportunity) utk ownership check."""
    frappe.only_for(("System Manager", "Sales User"))

    quotation = frappe.get_doc("Quotation", quotation_name)
    if quotation.docstatus != 0:
        frappe.throw("Hanya quotation draft yang bisa dibuatkan sign link")
    if not quotation.items:
        frappe.throw("Tambahkan item penawaran terlebih dahulu")

    opportunity_name = _resolve_opportunity(quotation)
    if opportunity_name:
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
        ["ilife_email", "ilife_customer_name", "opportunity_from", "party_name"],
        as_dict=True,
    ) if opportunity_name else None

    email, customer_name = "", ""
    if opp:
        email = opp.ilife_email or ""
        customer_name = opp.ilife_customer_name or ""
        if not email and opp.opportunity_from == "Lead" and opp.party_name:
            email = frappe.db.get_value("Lead", opp.party_name, "email_id") or ""
    if not email:
        if quotation.quotation_to == "Lead" and quotation.party_name:
            email = frappe.db.get_value("Lead", quotation.party_name, "email_id") or ""
    if not email:
        frappe.throw("Email customer tidak ditemukan pada Lead/Opportunity")
    if not customer_name:
        customer_name = frappe.db.get_value("Lead", quotation.party_name, "lead_name") or quotation.party_name

    token = secrets.token_hex(24)
    expiry = now_datetime() + timedelta(days=agreement_expiry_days())
    frappe.db.set_value(
        "Quotation",
        quotation.name,
        {
            "ilife_sign_token": token,
            "ilife_token_expiry": expiry,
            "ilife_email": email.strip().lower(),
            "ilife_customer_name": customer_name,
            "ilife_flow_status": "Menunggu Tanda Tangan",
        },
        update_modified=False,
    )
    frappe.db.commit()

    sign_url = f"/sign/{token}"
    frappe.db.set_value("Quotation", quotation.name, "ilife_sign_url", sign_url, update_modified=False)
    frappe.db.commit()
    return {"sign_url": sign_url, "sign_expiry": str(expiry), "email": email}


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
    if opp.ilife_purchase_type == "Cicilan":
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
    else:
        total = (
            frappe.db.get_value(
                "Item Price", {"item_code": item_code, "price_list": "Standard Selling"}, "price_list_rate"
            )
            or 0
        )
        template = None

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
            "ilife_purchase_type": opp.ilife_purchase_type,
            "ilife_tenure": opp.ilife_tenure,
            "ilife_include_subscription": opp.ilife_include_subscription,
            "ilife_consultation_note": opp.ilife_consultation_note,
            "ilife_email": opp.ilife_email,
            "ilife_customer_name": opp.ilife_customer_name,
            "ilife_flow_status": "Menunggu Tanda Tangan",
        }
    )
    quotation.insert(ignore_permissions=True)
    result = make_sign_link(quotation.name)
    return {"quotation": quotation.name, **result}
