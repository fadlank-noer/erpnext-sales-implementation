"""API publik (guest) untuk customer-facing Next.js app — doctype native ERPNext.

Alur (defining-requirement + klarifikasi):
  1. Customer AJUKAN KONSULTASI  -> Lead + Opportunity (status: Opportunity)
  2. Sales rep menangani di ERPNext (Opportunity management, buat Quotation,
     generate sign link)                                    -> status: Lead
  3. Customer e-sign quotation (token link)                 -> Signed
  4. Bon pre-payment + Midtrans                             -> Payment Pending -> Paid
  5. Delivery (Delivery Note)                               -> Delivery -> Done

Keamanan: akses data hanya lewat order_id (nama Opportunity) + email yang
tersimpan pada Opportunity itu sendiri.
"""

import base64
import re

import frappe
from frappe.utils import now_datetime

from ilife_orders.ilife import erp
from ilife_orders.ilife.utils import get_midtrans_config, midtrans_mock_mode

STATUSES = [
    "Opportunity",
    "Lead",
    "Signed",
    "Payment Pending",
    "Paid",
    "Delivery",
    "Done",
    "Cancelled",
]


def _admin_context():
    def wrap(fn):
        def inner(*args, **kwargs):
            frappe.set_user("Administrator")
            try:
                return fn(*args, **kwargs)
            finally:
                frappe.set_user("Guest")
        return inner
    return wrap


def _get_request_info():
    request = getattr(frappe.local, "request", None)
    if request is None:
        return "", ""
    ip = request.headers.get("X-Forwarded-For", "").split(",")[0].strip() or (
        getattr(request, "remote_addr", "") or ""
    )
    return ip, request.headers.get("User-Agent", "")


# ------------------------------------------------------------------ products
@frappe.whitelist(allow_guest=True, methods=["GET"])
def products():
    """Product list dari native Item + Item Price + konfigurasi plan."""
    rows = frappe.get_all(
        "Item",
        filters={"item_group": "Products", "disabled": 0, "is_sales_item": 1},
        fields=[
            "name",
            "item_name as product_name",
            "description",
            "ilife_subscription_price as subscription_price",
            "ilife_warranty_years as warranty_years",
            "ilife_product_type as product_type",
            "image",
        ],
        order_by="creation asc",
    )
    result = []
    for item in rows:
        price = frappe.db.get_value(
            "Item Price",
            {"item_code": item.name, "price_list": "Standard Selling"},
            "price_list_rate",
        )
        plans = frappe.get_all(
            "ILF Installment Plan",
            filters={"parenttype": "Item", "parent": item.name},
            fields=["tenure_years", "down_payment", "monthly_amount"],
            order_by="tenure_years asc",
        )
        result.append(
            {
                "name": item.name,
                "code": item.name,
                "product_name": item.product_name,
                "description": item.description,
                "outright_price": price or 0,
                "subscription_price": item.subscription_price,
                "warranty_years": item.warranty_years,
                "product_type": item.product_type or "Product",
                "image": item.image,
                "plans": plans,
            }
        )
    return result


# ------------------------------------------------------------------ consultation
@frappe.whitelist(allow_guest=True, methods=["POST"])
def create_consultation(
    product_code: str,
    purchase_type: str,
    customer_name: str,
    email: str,
    phone: str = "",
    address: str = "",
    tenure_years: str = "",
    include_subscription: int = 0,
    consultation_note: str = "",
):
    """Customer ajukan konsultasi -> Lead + Opportunity native (status: Opportunity).
    Sales rep akan menindaklanjuti di ERPNext (Opportunity management)."""
    product_code = (product_code or "").strip()
    if product_code and not frappe.db.exists("Item", product_code):
        frappe.throw("Product not found", frappe.DoesNotExistError)

    # Produk bertipe Subscription (mis. layanan servis filter) hanya punya satu
    # skema: langganan 12 bulan. Tidak ada pilihan Beli Putus / Cicilan.
    product_type = (
        frappe.db.get_value("Item", product_code, "ilife_product_type")
        if product_code
        else "Product"
    )
    if product_type == "Subscription":
        purchase_type = "Subscription"
        tenure_years = ""
        include_subscription = 1
    else:
        if purchase_type not in {"Beli Putus", "Cicilan"}:
            frappe.throw("purchase_type must be 'Beli Putus', 'Cicilan' or 'Subscription'")
        if purchase_type == "Cicilan" and str(tenure_years) not in {"3", "5", "7"}:
            frappe.throw("tenure_years must be 3, 5 or 7")
    if not re.match(r"[^@\s]+@[^@\s]+\.[^@\s]+", email or ""):
        frappe.throw("Invalid email")

    email = email.strip().lower()

    def _create():
        lead_name = frappe.db.get_value("Lead", {"email_id": email}, "name")
        if not lead_name:
            lead = frappe.get_doc(
                {
                    "doctype": "Lead",
                    "lead_name": customer_name.strip(),
                    "email_id": email,
                    "mobile_no": phone or "",
                    "lead_owner": "Administrator",
                }
            )
            lead.insert(ignore_permissions=True)
            lead_name = lead.name

        opportunity = frappe.get_doc(
            {
                "doctype": "Opportunity",
                "opportunity_from": "Lead",
                "party_name": lead_name,
                "opportunity_type": "Consultation",
                "transaction_date": now_datetime().date(),
                "ilife_product_code": product_code,
                "ilife_purchase_type": purchase_type,
                "ilife_tenure": tenure_years if purchase_type == "Cicilan" else None,
                "ilife_include_subscription": 1 if include_subscription else 0,
                "ilife_consultation_note": consultation_note or "",
                "ilife_email": email,
                "ilife_customer_name": customer_name.strip(),
            }
        )
        opportunity.insert(ignore_permissions=True)
        return {
            "opportunity_id": opportunity.name,
            "lead": lead_name,
            "status": "Opportunity",
        }

    return _admin_context()(_create)()


# ------------------------------------------------------------------ chain helpers
def _resolve_opportunity_name(order_id: str) -> str | None:
    """Terima nama Opportunity (CRM-OPP-...), atau fallback nama Quotation /
    Sales Order supaya link lama (mis. /sign/<token> -> /status) tetap jalan."""
    order_id = (order_id or "").strip()
    if not order_id:
        return None
    if frappe.db.exists("Opportunity", order_id):
        return order_id
    if frappe.db.exists("Quotation", order_id):
        return frappe.db.get_value("Quotation", order_id, "ilife_opportunity")
    if frappe.db.exists("Sales Order", order_id):
        quotation = frappe.db.get_value("Sales Order", order_id, "ilife_quotation")
        return frappe.db.get_value("Quotation", quotation, "ilife_opportunity") if quotation else None
    return None


def _opportunity_for_customer(opportunity_id: str, email: str):
    email = (email or "").strip().lower()
    opp_name = _resolve_opportunity_name(opportunity_id)
    if not opp_name:
        frappe.throw("Order not found", frappe.DoesNotExistError)
    stored_email = (frappe.db.get_value("Opportunity", opp_name, "ilife_email") or "").strip().lower()
    if not stored_email:
        lead = frappe.db.get_value("Opportunity", opp_name, "party_name")
        stored_email = (frappe.db.get_value("Lead", lead, "email_id") or "").strip().lower() if lead else ""
    if stored_email != email:
        frappe.throw("Order not found", frappe.DoesNotExistError)
    return frappe.get_doc("Opportunity", opp_name)


def _quotation_for_opportunity(opportunity_name: str):
    qname = frappe.db.get_value(
        "Quotation",
        {"ilife_opportunity": opportunity_name, "docstatus": ["<", 2]},
        "name",
        order_by="creation desc",
    )
    return frappe.get_doc("Quotation", qname) if qname else None


def _so_for_quotation(quotation_name: str):
    so_name = frappe.db.get_value(
        "Sales Order",
        {"ilife_quotation": quotation_name, "docstatus": ["<", 2]},
        "name",
        order_by="creation desc",
    )
    return frappe.get_doc("Sales Order", so_name) if so_name else None


# ------------------------------------------------------------------ sign page
@frappe.whitelist(allow_guest=True, methods=["GET"])
def agreement_by_token(token: str):
    """Data utk halaman /sign/<token> (link dibagikan sales rep)."""
    token = (token or "").strip()
    qname = frappe.db.get_value("Quotation", {"ilife_sign_token": token}, "name")
    if not qname:
        frappe.throw("Invalid sign link", frappe.DoesNotExistError)
    quotation = frappe.get_doc("Quotation", qname)
    item = quotation.items[0] if quotation.items else None
    price = (
        frappe.db.get_value(
            "Item Price", {"item_code": item.item_code, "price_list": "Standard Selling"}, "price_list_rate"
        )
        if item
        else 0
    )
    schedule = [
        {
            "payment_term": s.payment_term,
            "due_date": str(s.due_date or ""),
            "amount": float(s.payment_amount or 0),
        }
        for s in (quotation.get("payment_schedule") or [])
    ]
    signed = bool(quotation.get("ilife_signature"))
    signature = quotation.get("ilife_signature") or ""
    so = _so_for_quotation(quotation.name)
    paid = bool(so and _is_paid(so))
    return {
        "sign_status": "Signed" if signed else "Sent",
        # customer boleh tanda tangan selama belum ada signature tersimpan
        "can_sign": not signature and quotation.docstatus != 2,
        "signed": signed,
        "signature": signature if signature.startswith("data:") else "",
        "signed_at": str(quotation.get("ilife_signed_at") or ""),
        "token_expiry": str(quotation.ilife_token_expiry),
        "document_text": _document_text(quotation),
        "signer_name": quotation.ilife_signer_name,
        "payment": {
            "paid": paid,
            # pembayaran hanya setelah customer benar-benar menandatangani
            "can_pay": signed and not paid,
            "gross_amount": float(schedule[0]["amount"]) if schedule else float(quotation.grand_total or 0),
        },
        "order": {
            "id": quotation.name,
            "opportunity": quotation.ilife_opportunity,
            "status": quotation.ilife_flow_status or "Menunggu Tanda Tangan",
            "customer_name": quotation.ilife_customer_name,
            "email": quotation.ilife_email,
            "purchase_type": quotation.ilife_purchase_type,
            "tenure_years": quotation.ilife_tenure,
            "down_payment": float(schedule[0]["amount"]) if schedule else float(quotation.grand_total or 0),
            "monthly_amount": float(schedule[1]["amount"]) if len(schedule) > 1 else 0,
            "total_amount": float(quotation.grand_total or 0),
            "payment_due_now": float(schedule[0]["amount"]) if schedule else float(quotation.grand_total or 0),
            "include_subscription": bool(quotation.ilife_include_subscription),
            "subscription_amount": float(
                frappe.db.get_value("Item", item.item_code, "ilife_subscription_price") if item else 0
            ),
            "schedule": schedule,
            "outright_price": price or 0,
        },
    }


def _document_text(quotation) -> str:
    from ilife_orders.ilife.utils import rupiah

    item = quotation.items[0] if quotation.items else None
    item_doc = (
        frappe.db.get_value(
            "Item", item.item_code, ["item_name", "ilife_subscription_price", "ilife_warranty_years"], as_dict=True
        )
        if item
        else None
    )
    schedule = quotation.get("payment_schedule") or []
    if quotation.ilife_purchase_type == "Subscription":
        plan = frappe.db.get_value(
            "Subscription Plan",
            {"item": item.item_code if item else None},
            ["plan_name", "cost", "billing_interval", "billing_interval_count"],
            as_dict=True,
        )
        months = int(plan.billing_interval_count or 12) if plan else 12
        scheme = (
            f"Langganan {plan.plan_name if plan else 'layanan servis filter'} selama {months} bulan: "
            f"{rupiah(quotation.grand_total)} per periode (aktivasi setelah pembayaran diterima). "
            f"Termasuk servis filter & pembersihan unit on-demand selama masa langganan."
        )
        due_now = quotation.grand_total
    elif quotation.ilife_purchase_type == "Cicilan":
        n = int(quotation.ilife_tenure or 0) * 12
        scheme = (
            f"Cicilan {quotation.ilife_tenure} tahun: DP {rupiah(schedule[0].payment_amount)} + "
            f"{rupiah(schedule[1].payment_amount)}/bulan x {n - 1} kali (total {rupiah(quotation.grand_total)}). "
            f"Termasuk paket servis filter rutin dan garansi penuh selama masa tenor."
        )
        due_now = schedule[0].payment_amount if schedule else 0
    else:
        scheme = f"Beli putus: {rupiah(quotation.grand_total)} (produk saja), garansi penuh {item_doc.ilife_warranty_years if item_doc else 1} tahun."
        due_now = quotation.grand_total
    if quotation.ilife_purchase_type == "Subscription":
        subscription = "Termasuk dalam paket langganan (tanpa biaya subscription tambahan)."
    else:
        subscription = (
            f"Subscription on-demand filter & servis: {rupiah(item_doc.ilife_subscription_price)}/tahun "
            f"(aktif setelah pembayaran diterima)."
            if quotation.ilife_include_subscription
            else "Tanpa subscription on-demand."
        )
    schedule_lines = "\n".join(
        f"  - {s.payment_term or 'Pembayaran'}: {rupiah(s.payment_amount)} (jatuh tempo {s.due_date})"
        for s in schedule
    )
    return f"""PERJANJIAN PEMBELIAN & LAYANAN i-LIFE
Nomor Quotation: {quotation.name}
Tanggal       : {quotation.transaction_date}

PELANGGAN
{quotation.ilife_customer_name} ({quotation.ilife_email})

PRODUK
{item_doc.item_name if item_doc else '-'} ({item.item_code if item else '-'})

SKEMA PEMBELIAN
{scheme}

JADWAL PEMBAYARAN
{schedule_lines}

{subscription}

KETENTUAN
1. Pembayaran pre-payment (bon) sebesar {rupiah(due_now)} dilakukan melalui payment link Midtrans setelah dokumen ini ditandatangani.
2. Pengiriman & instalasi dijadwalkan setelah pembayaran terverifikasi.
3. Pesanan Cicilan tercatat sebagai Payment Schedule pada Sales Order (jadwal cicilan resmi).
4. Tanda tangan elektronik pada dokumen ini sah dan mengikat kedua belah pihak.
"""


@frappe.whitelist(allow_guest=True, methods=["POST"])
def sign_agreement(token: str, signer_name: str, signature_image: str):
    """Customer e-sign -> simpan ke field Signature native ERPNext + Sales Order."""
    token = (token or "").strip()
    qname = frappe.db.get_value("Quotation", {"ilife_sign_token": token}, "name")
    if not qname:
        frappe.throw("Invalid sign link", frappe.DoesNotExistError)
    quotation = frappe.get_doc("Quotation", qname)
    if quotation.docstatus == 2:
        frappe.throw("Quotation sudah dibatalkan")
    if quotation.get("ilife_signature"):
        frappe.throw("Agreement already signed")
    if quotation.ilife_token_expiry and quotation.ilife_token_expiry < now_datetime():
        frappe.throw("Sign link has expired")
    signer_name = (signer_name or "").strip()
    if not signer_name:
        frappe.throw("Signer name is required")
    signature_data = _validate_signature_data(signature_image)

    ip, ua = _get_request_info()

    import hashlib

    signature_hash = hashlib.sha256(
        f"{quotation.name}|{signer_name}|{ip}|{now_datetime()}".encode()
    ).hexdigest()

    def _sign():
        # field ilife_signature bertipe "Signature" (native Frappe, docs:
        # docs.frappe.io/erpnext/electronic-signature) -> simpan data URL langsung.
        frappe.db.set_value(
            "Quotation",
            quotation.name,
            {
                "ilife_signature": signature_data,
                "ilife_signer_name": signer_name,
                "ilife_signature_hash": signature_hash,
                "ilife_signed_at": now_datetime(),
                "ilife_signer_ip": ip,
                "ilife_signer_user_agent": (ua or "")[:500],
            },
        )
        so_name = erp.ensure_sales_order_for_quotation(quotation.name)
        frappe.db.set_value("Quotation", quotation.name, "ilife_flow_status", "Ditandatangani")
        return so_name

    _admin_context()(_sign)()
    so_name = frappe.db.get_value(
        "Sales Order", {"ilife_quotation": quotation.name, "docstatus": ["<", 2]}, "name"
    )
    return {"order_id": quotation.name, "status": "Ditandatangani", "sales_order": so_name}


def _validate_signature_data(data_url: str) -> str:
    """Validasi data URL tanda tangan (hasil canvas draw) sebelum disimpan."""
    if not data_url:
        frappe.throw("Signature image is required")
    m = re.match(r"data:image/(png|jpe?g|webp);base64,(.+)", data_url or "", re.DOTALL)
    if not m:
        frappe.throw("signature_image must be a base64 data URL (png/jpeg/webp)")
    b64 = re.sub(r"\s+", "", m.group(2))
    try:
        content = base64.b64decode(b64, validate=True)
    except Exception:
        frappe.throw("Signature image is not valid base64")
    if len(content) < 200:
        frappe.throw("Tanda tangan masih kosong. Silakan gambar tanda tangan terlebih dahulu.")
    if len(content) > 2_000_000:
        frappe.throw("Signature image too large (max 2MB)")
    return f"data:image/{m.group(1).lower()};base64,{b64}"


# ------------------------------------------------------------------ status
@frappe.whitelist(allow_guest=True, methods=["POST"])
def order_status(order_id: str, email: str):
    """Customer check status: chain Opportunity -> Quotation -> SO -> PR -> PE -> DN -> Subscription."""
    opportunity = _opportunity_for_customer(order_id, email)
    item_code = opportunity.ilife_product_code
    item = frappe.db.get_value("Item", item_code, ["item_name"], as_dict=True) if item_code else None

    quotation = _quotation_for_opportunity(opportunity.name)
    signed = bool(quotation and (quotation.docstatus == 1 or quotation.get("ilife_signature")))
    has_signature = bool(quotation and quotation.get("ilife_signature"))
    so = _so_for_quotation(quotation.name) if quotation else None
    pr_name = (
        frappe.db.get_value(
            "Payment Request",
            {"reference_doctype": "Sales Order", "reference_name": so.name, "docstatus": ["<", 2]},
            "name",
        )
        if so
        else None
    )
    pe_name = (
        frappe.db.get_value(
            "Payment Entry Reference", {"reference_name": so.name, "docstatus": 1}, "parent"
        )
        if so
        else None
    )
    advance_paid = float(so.advance_paid or 0) if so else 0
    paid = bool(pe_name) or advance_paid > 0
    dn_name = frappe.db.get_value("Sales Order", so.name, "ilife_delivery_note") if so else None
    dn_docstatus = frappe.db.get_value("Delivery Note", dn_name, "docstatus") if dn_name else None
    dn_draft = dn_name if dn_name and dn_docstatus == 0 else None
    dn_submitted = dn_name if dn_name and dn_docstatus == 1 else None
    subscription = erp.subscription_for_so(so.name) if so else None
    order_done = bool(frappe.db.get_value("Sales Order", so.name, "ilife_done")) if so else False

    reached = {
        "Opportunity": True,
        "Lead": True,  # Lead dibuat bersamaan dengan pengajuan konsultasi
        "Signed": signed,
        "Payment Pending": bool(pr_name),
        "Paid": paid,
        "Delivery": bool(dn_draft) or bool(dn_submitted),
        "Done": bool(dn_submitted) or order_done,
    }
    current = "Opportunity"
    for s in STATUSES:
        # "Lead" baru jadi current setelah quotation dibuat oleh sales rep
        if s == "Lead" and not quotation:
            continue
        if reached.get(s):
            current = s
    if opportunity.status == "Lost":
        current = "Cancelled"

    timeline = [
        {
            "status": s,
            "reached": reached.get(s, False) or (s == "Cancelled" and opportunity.status == "Lost"),
            "current": s == current,
        }
        for s in STATUSES
    ]

    schedule = (
        [
            {
                "installment_no": i + 1,
                "payment_term": s.payment_term,
                "due_date": str(s.due_date or ""),
                "amount": float(s.payment_amount or 0),
                "status": "Paid" if float(s.paid_amount or 0) >= float(s.payment_amount or 0) else "Unpaid",
                "paid_amount": float(s.paid_amount or 0),
            }
            for i, s in enumerate(so.get("payment_schedule") or [])
        ]
        if so
        else []
    )

    dp = float(schedule[0]["amount"]) if schedule else 0
    snap_token = frappe.db.get_value("Payment Request", pr_name, "ilife_snap_token") if pr_name else None

    return {
        "order": {
            "id": opportunity.name,
            "status": current,
            "opportunity_status": opportunity.status,
            "customer_name": opportunity.ilife_customer_name,
            "email": opportunity.ilife_email,
            "product_name": item.item_name if item else "",
            "product_code": item_code or "",
            "purchase_type": opportunity.ilife_purchase_type,
            "tenure_years": opportunity.ilife_tenure,
            "down_payment": dp,
            "monthly_amount": float(schedule[1]["amount"]) if len(schedule) > 1 else 0,
            "total_amount": float(quotation.grand_total or 0) if quotation else 0,
            "payment_due_now": dp,
            "include_subscription": bool(opportunity.ilife_include_subscription),
            "subscription_amount": float(
                frappe.db.get_value("Item", item_code, "ilife_subscription_price") if item_code else 0
            ),
            "payment_status": frappe.db.get_value("Sales Order", so.name, "ilife_payment_status") if so else None,
            "sales_order": so.name if so else None,
            "delivery_note": dn_submitted or dn_draft or None,
            "payment_request": pr_name,
            "payment_entry": pe_name,
            "sync_status": "Synced" if so else "Pending",
            "is_subscription": bool(so.get("is_subscription")) if so else bool(
                opportunity.ilife_purchase_type == "Subscription"
            ),
            "done": order_done,
            "quotation": quotation.name if quotation else None,
            "signer_name": quotation.ilife_signer_name if quotation else None,
            "signed_at": str(quotation.ilife_signed_at or "") if quotation else "",
        },
        "timeline": timeline,
        "installments": schedule,
        "subscription": subscription,
        "payment": {
            "can_pay": has_signature,
            "has_snap_token": bool(snap_token),
            "mock_mode": midtrans_mock_mode(),
            "payment_status": frappe.db.get_value("Sales Order", so.name, "ilife_payment_status") if so else None,
        },
    }


def _is_paid(so) -> bool:
    """True bila pre-payment/bon sudah settle (dipakai webhook Midtrans)."""
    if so is None:
        return False
    if float(so.get("advance_paid") or 0) > 0:
        return True
    pr_status = frappe.db.get_value(
        "Payment Request",
        {"reference_doctype": "Sales Order", "reference_name": so.name, "docstatus": ["<", 2]},
        "status",
    )
    return pr_status == "Paid"


# ------------------------------------------------------------------ payment
@frappe.whitelist(allow_guest=True, methods=["POST"])
def create_snap_token(order_id: str, email: str):
    """Ditandatangani -> Menunggu Pembayaran: Snap token Midtrans (atau mock)."""
    from ilife_orders.ilife.utils import rupiah

    opportunity = _opportunity_for_customer(order_id, email)

    def _create():
        quotation = _quotation_for_opportunity(opportunity.name)
        if not quotation:
            frappe.throw("Quotation belum dibuat oleh sales rep")
        if not quotation.get("ilife_signature"):
            frappe.throw("Perjanjian belum ditandatangani. Minta customer tanda tangan dulu.")
        # Sales Order bisa belum ada bila quotation di-submit manual dari desk
        # (atau dokumen lama) -> buat sekarang supaya pembayaran tidak gagal.
        so = _so_for_quotation(quotation.name) or frappe.get_doc(
            "Sales Order", erp.ensure_sales_order_for_quotation(quotation.name)
        )
        amount = erp.get_dp_amount(so)
        pr_name = erp.create_payment_request_for_dp(so)
        pr = frappe.get_doc("Payment Request", pr_name)
        config = get_midtrans_config()
        if config["server_key"]:
            from ilife_orders.ilife import midtrans

            snap = midtrans.create_snap_token(
                order_id=pr.ilife_midtrans_order_id,
                gross_amount=int(amount),
                customer={"customer_name": so.customer, "email": opportunity.ilife_email},
                config=config,
            )
            pr.db_set("ilife_snap_token", snap["token"])
            pr.db_set("payment_url", snap.get("redirect_url", ""))
            mock = False
        else:
            pr.db_set("ilife_snap_token", f"MOCK-{pr.ilife_midtrans_order_id}")
            mock = True
        frappe.db.set_value("Sales Order", so.name, "ilife_snap_token", pr.ilife_snap_token)
        frappe.db.set_value("Sales Order", so.name, "ilife_midtrans_order_id", pr.ilife_midtrans_order_id)
        frappe.db.set_value("Quotation", quotation.name, "ilife_flow_status", "Menunggu Pembayaran")
        frappe.db.commit()
        return {
            "order_id": quotation.name,
            "status": "Payment Pending",
            "snap_token": pr.ilife_snap_token,
            "redirect_url": pr.get("payment_url") or "",
            "mock": mock,
            "gross_amount": amount,
            "amount_display": rupiah(amount),
        }

    return _admin_context()(_create)()


@frappe.whitelist(allow_guest=True, methods=["POST"])
def confirm_payment(order_id: str, email: str):
    """Verifikasi transaksi ke Midtrans (dipakai Snap onSuccess). Idempotent."""
    return check_payment_status(order_id, email)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def check_payment_status(order_id: str, email: str):
    """Tombol "Cek Status Pembayaran" — pengganti webhook untuk dev/lokal.

    Menanyakan status transaksi ke Midtrans Status API lalu mencatat Payment
    Entry bila sudah settlement/capture. Aman dipanggil berkali-kali.
    """
    opportunity = _opportunity_for_customer(order_id, email)

    def _check():
        quotation = _quotation_for_opportunity(opportunity.name)
        if not quotation:
            frappe.throw("Quotation belum dibuat oleh sales rep")
        if not quotation.get("ilife_signature"):
            frappe.throw("Perjanjian belum ditandatangani")
        so = _so_for_quotation(quotation.name) or frappe.get_doc(
            "Sales Order", erp.ensure_sales_order_for_quotation(quotation.name)
        )
        result = _check_so_payment(so.name)
        result["order_id"] = opportunity.name
        return result

    return _admin_context()(_check)()


def _check_so_payment(so_name: str) -> dict:
    """Cek status transaksi Midtrans utk satu Sales Order (dipakai guest & desk)."""
    from ilife_orders.ilife import midtrans

    so = frappe.get_doc("Sales Order", so_name)
    result = {
        "sales_order": so.name,
        "transaction_status": None,
        "payment_status": frappe.db.get_value("Sales Order", so.name, "ilife_payment_status"),
        "paid": _is_paid(so),
        "mock": midtrans_mock_mode(),
        "message": None,
    }
    if result["paid"]:
        result["payment_status"] = result["payment_status"] or "Paid"
        return _with_subscription(result, so)

    midtrans_order_id = frappe.db.get_value("Sales Order", so.name, "ilife_midtrans_order_id")
    if midtrans_mock_mode():
        result["message"] = "Midtrans belum dikonfigurasi (mock mode)."
        return _with_subscription(result, so)
    if not midtrans_order_id:
        result["message"] = "Belum ada transaksi Midtrans untuk order ini."
        return _with_subscription(result, so)

    snap = midtrans.get_transaction_status(midtrans_order_id, get_midtrans_config())
    transaction_status = snap.get("transaction_status")
    result["transaction_status"] = transaction_status
    result["gross_amount"] = snap.get("gross_amount")

    if transaction_status in {"settlement", "capture"}:
        erp.create_payment_entry_settled(
            so.name, erp.get_dp_amount(so), mode="Settlement", ref_no=midtrans_order_id
        )
        result["paid"] = True
        result["payment_status"] = "Settlement" if transaction_status == "settlement" else "Capture"
    elif transaction_status in {"deny", "cancel", "expire", "failure"}:
        frappe.db.set_value("Sales Order", so.name, "ilife_payment_status", "Failed")
        result["payment_status"] = "Failed"
    elif transaction_status == "not_found":
        result["payment_status"] = "Pending"
        result["message"] = (
            "Transaksi belum dibuat di Midtrans. Buka \"Bayar Sekarang\", pilih metode "
            "pembayaran sampai muncul instruksi, lalu cek lagi."
        )
    else:
        result["payment_status"] = "Pending"
        result["message"] = "Pembayaran belum diterima. Selesaikan pembayaran lalu cek lagi."
    return _with_subscription(result, so)


def _with_subscription(result: dict, so) -> dict:
    result["subscription"] = erp.subscription_for_so(so.name)
    return result


@frappe.whitelist(allow_guest=True, methods=["POST"])
def simulate_payment(order_id: str, email: str):
    """MOCK MODE ONLY: simulasi settlement tanpa Midtrans asli. Idempotent."""
    if not midtrans_mock_mode():
        frappe.throw("Simulate payment is only available in mock mode", frappe.PermissionError)
    opportunity = _opportunity_for_customer(order_id, email)

    def _pay():
        quotation = _quotation_for_opportunity(opportunity.name)
        if not quotation:
            frappe.throw("Quotation belum dibuat oleh sales rep")
        so = _so_for_quotation(quotation.name) or frappe.get_doc(
            "Sales Order", erp.ensure_sales_order_for_quotation(quotation.name)
        )
        midtrans_order_id = frappe.db.get_value("Sales Order", so.name, "ilife_midtrans_order_id")
        erp.create_payment_entry_settled(so.name, erp.get_dp_amount(so), mode="Mock", ref_no=midtrans_order_id)
        return {"order_id": quotation.name, "status": "Paid", "payment_status": "Mock"}

    return _admin_context()(_pay)()
