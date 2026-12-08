"""Shared helpers: config dari site_config.json, formatting."""

import frappe


def get_midtrans_config() -> dict:
    """Midtrans sandbox/production keys dibaca dari site_config.json:
        bench set-config -g midtrans_server_key SB-Mid-server-xxx
        bench set-config -g midtrans_client_key SB-Mid-client-xxx
        bench set-config -g midtrans_is_production false
    Kalau server_key kosong -> app jalan dalam MOCK mode (payment disimulasikan).
    """
    return {
        "server_key": frappe.conf.get("midtrans_server_key") or "",
        "client_key": frappe.conf.get("midtrans_client_key") or "",
        "is_production": bool(frappe.conf.get("midtrans_is_production")),
    }


def midtrans_mock_mode() -> bool:
    return not get_midtrans_config()["server_key"]


def agreement_expiry_days() -> int:
    return int(frappe.conf.get("ilife_agreement_expiry_days") or 3)


def rupiah(value) -> str:
    return f"Rp{int(value or 0):,}".replace(",", ".")
