"""Midtrans HTTP notification (webhook) — native Payment Entry sebagai pemasukan.

Konfigurasi URL notification di Midtrans dashboard:
    http://<host>:8006/api/method/ilife_orders.api.payments.midtrans_webhook
Untuk local dev gunakan ngrok/cloudflared; tanpa server key, pakai simulate_payment.
"""

import frappe

from ilife_orders.ilife import erp
from ilife_orders.ilife.midtrans import verify_signature
from ilife_orders.ilife.utils import get_midtrans_config


@frappe.whitelist(allow_guest=True, methods=["POST"])
def midtrans_webhook():
    config = get_midtrans_config()
    if not config["server_key"]:
        frappe.throw("Mock mode: webhook disabled", frappe.PermissionError)

    payload = frappe.local.request.get_json(silent=True) if getattr(frappe.local, "request", None) else None
    if not payload:
        payload = dict(frappe.form_dict)
    order_id = payload.get("order_id", "")
    status_code = str(payload.get("status_code", ""))
    gross_amount = payload.get("gross_amount", "0")
    signature_key = payload.get("signature_key", "")
    transaction_status = payload.get("transaction_status", "")
    fraud_status = payload.get("fraud_status", "")

    if not verify_signature(order_id, status_code, gross_amount, signature_key, config):
        frappe.throw("Invalid signature", frappe.PermissionError)

    so_name = frappe.db.get_value("Sales Order", {"ilife_midtrans_order_id": order_id}, "name")
    if not so_name:
        frappe.throw("Unknown order", frappe.DoesNotExistError)
    so = frappe.get_doc("Sales Order", so_name)

    from ilife_orders.ilife.api.public import _admin_context, _is_paid

    def _apply():
        if _is_paid(so):
            return {"ok": True, "already_paid": True}
        if transaction_status in {"settlement", "capture"}:
            if transaction_status == "capture" and fraud_status not in {"accept", ""}:
                _mark_failed(so, f"fraud_status={fraud_status}")
            else:
                erp.create_payment_entry_settled(so.name, float(gross_amount), mode="Settlement", ref_no=order_id)
        elif transaction_status in {"deny", "cancel", "expire", "failure"}:
            _mark_failed(so, transaction_status)
        return {"ok": True}

    result = _admin_context()(_apply)()
    frappe.set_user("Guest")
    return result


def _mark_failed(so, reason: str):
    frappe.db.set_value("Sales Order", so.name, "ilife_payment_status", "Failed")
    frappe.db.set_value("Quotation", so.ilife_quotation, "ilife_flow_status", "Menunggu Pembayaran")
