"""Midtrans Snap API client (https://docs.midtrans.com/docs)."""

import base64
import hashlib

import frappe
import requests

SNAP_API = {
    "sandbox": "https://app.sandbox.midtrans.com/snap/v1/transactions",
    "production": "https://app.midtrans.com/snap/v1/transactions",
}


def create_snap_token(order_id: str, gross_amount: int, customer: dict, config: dict) -> dict:
    """POST /snap/v1/transactions (Basic auth: base64(server_key + ":")).

    Ref: https://docs.midtrans.com/docs/snap-snap-integration-guide
    Response sukses 201 -> {"token": "...", "redirect_url": "..."}.
    """
    auth = base64.b64encode(f"{config['server_key']}:".encode()).decode()
    payload = {
        "transaction_details": {"order_id": order_id, "gross_amount": int(gross_amount)},
        "credit_card": {"secure": True},
        "customer_details": {
            "first_name": customer.get("customer_name", "Customer"),
            "email": customer.get("email"),
        },
    }
    try:
        response = requests.post(
            SNAP_API["production" if config["is_production"] else "sandbox"],
            json=payload,
            headers={
                "Authorization": f"Basic {auth}",
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            timeout=30,
        )
    except requests.RequestException as exc:
        frappe.log_error(f"Midtrans snap request failed: {exc}", "ilife_orders")
        frappe.throw(f"Tidak bisa menghubungi Midtrans: {exc}")

    if response.status_code != 201:
        detail = _midtrans_error_detail(response)
        frappe.log_error(f"Midtrans snap error {response.status_code}: {response.text}", "ilife_orders")
        frappe.throw(f"Midtrans error {response.status_code}: {detail}")
    data = response.json()
    return {"token": data["token"], "redirect_url": data.get("redirect_url", "")}


def _midtrans_error_detail(response) -> str:
    """Ambil pesan asli Midtrans supaya sales rep tahu penyebabnya (401 = server
    key salah, 4xx = parameter, dsb)."""
    try:
        data = response.json()
    except ValueError:
        return (response.text or "")[:300] or "unknown error"
    messages = []
    if data.get("status_message"):
        messages.append(str(data["status_message"]))
    for err in data.get("error_messages") or []:
        messages.append(str(err))
    return "; ".join(messages) or (response.text or "")[:300] or "unknown error"


def get_transaction_status(order_id: str, config: dict) -> dict:
    """GET /v2/{order_id}/status - dipakai untuk cek pembayaran tanpa webhook."""
    base = "https://api.midtrans.com" if config["is_production"] else "https://api.sandbox.midtrans.com"
    auth = base64.b64encode(f"{config['server_key']}:".encode()).decode()
    response = requests.get(
        f"{base}/v2/{order_id}/status",
        headers={"Authorization": f"Basic {auth}", "Accept": "application/json"},
        timeout=30,
    )
    if response.status_code == 404:
        # transaksi belum pernah dibuat / order_id tidak dikenal
        return {"transaction_status": "not_found", "status_code": "404", "order_id": order_id}
    if response.status_code != 200:
        detail = _midtrans_error_detail(response)
        frappe.log_error(f"Midtrans status error {response.status_code}: {response.text}", "ilife_orders")
        frappe.throw(f"Midtrans status error {response.status_code}: {detail}")
    data = response.json()
    # Midtrans kadang membalas HTTP 200 dengan status_code "404" saat transaksi
    # belum pernah dibuat (baru snap token, belum pilih metode bayar).
    if str(data.get("status_code")) == "404" or not data.get("transaction_status"):
        return {"transaction_status": "not_found", **data}
    return data


def verify_signature(order_id: str, status_code: str, gross_amount, signature_key: str, config: dict) -> bool:
    """signature_key = sha512(order_id + status_code + gross_amount + server_key)"""
    if not config["server_key"]:
        return False
    expected = hashlib.sha512(
        f"{order_id}{status_code}{gross_amount}{config['server_key']}".encode()
    ).hexdigest()
    return expected == signature_key
