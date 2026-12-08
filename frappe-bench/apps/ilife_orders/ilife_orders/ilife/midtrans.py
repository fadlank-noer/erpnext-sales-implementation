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
    auth = base64.b64encode(f"{config['server_key']}:".encode()).decode()
    payload = {
        "transaction_details": {"order_id": order_id, "gross_amount": int(gross_amount)},
        "customer_details": {
            "first_name": customer.get("customer_name", "Customer"),
            "email": customer.get("email"),
        },
    }
    response = requests.post(
        SNAP_API["production" if config["is_production"] else "sandbox"],
        json=payload,
        headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"},
        timeout=30,
    )
    if response.status_code != 201:
        frappe.log_error(f"Midtrans snap error {response.status_code}: {response.text}", "ilife_orders")
        frappe.throw(f"Midtrans error: {response.status_code}")
    data = response.json()
    return {"token": data["token"], "redirect_url": data.get("redirect_url", "")}


def get_transaction_status(order_id: str, config: dict) -> dict:
    """GET /v2/{order_id}/status - dipakai untuk verify payment tanpa menunggu webhook."""
    base = "https://api.midtrans.com" if config["is_production"] else "https://api.sandbox.midtrans.com"
    auth = base64.b64encode(f"{config['server_key']}:".encode()).decode()
    response = requests.get(
        f"{base}/v2/{order_id}/status",
        headers={"Authorization": f"Basic {auth}", "Accept": "application/json"},
        timeout=30,
    )
    if response.status_code != 200:
        frappe.log_error(f"Midtrans status error {response.status_code}: {response.text}", "ilife_orders")
        frappe.throw(f"Midtrans status error: {response.status_code}")
    return response.json()


def verify_signature(order_id: str, status_code: str, gross_amount, signature_key: str, config: dict) -> bool:
    """signature_key = sha512(order_id + status_code + gross_amount + server_key)"""
    if not config["server_key"]:
        return False
    expected = hashlib.sha512(
        f"{order_id}{status_code}{gross_amount}{config['server_key']}".encode()
    ).hexdigest()
    return expected == signature_key
