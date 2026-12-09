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


def get_storefront_url() -> str:
    """Base URL storefront Next.js (halaman customer). Diatur sekali:
        bench set-config -g ilife_storefront_url http://localhost:3000
    Dipakai untuk membentuk link tanda tangan absolut yang siap dibagikan."""
    url = (frappe.conf.get("ilife_storefront_url") or "http://localhost:3000").strip()
    return url.rstrip("/")


def sign_page_url(token: str) -> str:
    """Link tanda tangan absolut utk customer (Next.js /sign/<token>)."""
    return f"{get_storefront_url()}/sign/{(token or '').strip()}"


def rupiah(value) -> str:
    return f"Rp{int(value or 0):,}".replace(",", ".")
