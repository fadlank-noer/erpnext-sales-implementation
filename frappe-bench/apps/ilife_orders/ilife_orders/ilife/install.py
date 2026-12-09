"""Instalasi & seeding app i-Life (native ERPNext doctypes).

Custom hanya: integrasi Midtrans + signing fields. Semua bisnis memakai native:
Quotation (quote+sign), Sales Order + Payment Schedule (cicilan), Payment Request,
Payment Entry (pemasukan), Delivery Note + Stock, Subscription (layanan tahunan).
"""

import frappe
from datetime import datetime as _datetime

# ------------------------------------------------------------------ constants
PRODUCTS = [
    {
        "code": "WP-500",
        "item_name": "i-Life WP-500 Compact",
        "description": "Water purifier RO 4-stage untuk apartemen / rumah kecil. Kapasitas 500 GPD.",
        "outright_price": 4500000,
        "plans": [
            {"tenure_years": 3, "down_payment": 1000000, "monthly_amount": 150000},
            {"tenure_years": 5, "down_payment": 1000000, "monthly_amount": 100000},
            {"tenure_years": 7, "down_payment": 1000000, "monthly_amount": 80000},
        ],
    },
    {
        "code": "WP-800",
        "item_name": "i-Life WP-800 Family",
        "description": "Water purifier RO 5-stage + alkaline untuk rumah tangga. Kapasitas 800 GPD.",
        "outright_price": 8500000,
        "plans": [
            {"tenure_years": 3, "down_payment": 1500000, "monthly_amount": 250000},
            {"tenure_years": 5, "down_payment": 1500000, "monthly_amount": 175000},
            {"tenure_years": 7, "down_payment": 1500000, "monthly_amount": 140000},
        ],
    },
    {
        "code": "WP-1200",
        "item_name": "i-Life WP-1200 Prime",
        "description": "Water purifier komersial RO 7-stage + UV untuk rumah besar / kantor. Kapasitas 1200 GPD.",
        "outright_price": 15000000,
        "plans": [
            {"tenure_years": 3, "down_payment": 3000000, "monthly_amount": 450000},
            {"tenure_years": 5, "down_payment": 3000000, "monthly_amount": 310000},
            {"tenure_years": 7, "down_payment": 3000000, "monthly_amount": 250000},
        ],
    },
]

SUBSCRIPTION_PRICE = 1500000  # on-demand filter & service, IDR / year
WARRANTY_YEARS = 1
STOCK_QTY = 25
STOCK_RATE_FACTOR = 0.5  # valuation cost as fraction of price


def after_install():
    try:
        setup_demo_company()
    except Exception:
        frappe.log_error("setup_demo_company failed during after_install", "ilife_orders")
        frappe.db.rollback()
    seed_products()
    seed_subscription_plan()
    create_custom_fields()
    sync_custom_fields()
    migrate_sales_order_flags()
    create_mode_of_payment()
    create_website_theme()
    configure_sidebar()
    ensure_pg_if_functions()


# ------------------------------------------------------------------ company & master
def get_company_name():
    return frappe.db.get_value("Company", {}, "name", order_by="creation asc")


def setup_demo_company():
    """Company demo + master data standar yang dibutuhkan integrasi.
    Fresh container install melewati patch erpnext (set_as_patched) sehingga
    banyak master bawaan tidak ada -> di-seed di sini. Idempotent."""
    _ensure_master_data()
    if frappe.db.exists("Company", {}):
        return
    for warehouse_type in ("Transit", "Stock"):
        if not frappe.db.exists("Warehouse Type", warehouse_type):
            # Warehouse Type autoname "Prompt" -> nama via field "name"
            frappe.get_doc(
                {
                    "doctype": "Warehouse Type",
                    "name": warehouse_type,
                    "description": f"{warehouse_type} warehouse",
                }
            ).insert(ignore_permissions=True)
    company = frappe.get_doc(
        {
            "doctype": "Company",
            "company_name": "i-Life Demo",
            "company_email": "dev@ilife.local",
            "default_currency": "IDR",
            "country": "Indonesia",
        }
    )
    company.insert(ignore_permissions=True)
    gd = frappe.get_single("Global Defaults")
    gd.default_company = company.name
    gd.default_currency = "IDR"
    gd.save(ignore_permissions=True)
    frappe.db.commit()


def _ensure_master_data():
    """Root group + leaf non-group untuk Customer Group/Territory/Item Group, UOM, Price List."""
    from ilife_orders.ilife import erp

    erp._ensure_tree(
        "Customer Group", "customer_group_name", "All Customer Groups", "Individual",
        "parent_customer_group",
    )
    erp._ensure_tree(
        "Territory", "territory_name", "All Territories", "Indonesia", "parent_territory",
    )
    erp._ensure_tree(
        "Item Group", "item_group_name", "All Item Groups", "Products", "parent_item_group",
    )
    if not frappe.db.exists("UOM", "Unit"):
        frappe.get_doc({"doctype": "UOM", "uom_name": "Unit"}).insert(ignore_permissions=True)
    # Opportunity Type + Sales Stage masters
    for opp_type in ("Sales", "Consultation"):
        if not frappe.db.exists("Opportunity Type", opp_type):
            frappe.get_doc(
                {"doctype": "Opportunity Type", "__newname": opp_type, "description": ""}
            ).insert(ignore_permissions=True)
    for stage in ("Prospecting", "Qualification", "Needs Analysis", "Quotation", "Negotiation", "Closed"):
        if not frappe.db.exists("Sales Stage", stage):
            frappe.get_doc(
                {"doctype": "Sales Stage", "stage_name": stage}
            ).insert(ignore_permissions=True)

    # Fiscal Year utk tahun berjalan + berikutnya (dibutuhkan Payment Entry / SO)
    from datetime import datetime as _dt
    from frappe.utils import getdate as _getdate

    year_now = _getdate(_dt.now()).year
    for year in (year_now, year_now + 1):
        fy_name = f"FY {year}"
        if not frappe.db.exists("Fiscal Year", fy_name):
            frappe.get_doc(
                {
                    "doctype": "Fiscal Year",
                    "year": fy_name,
                    "year_start_date": f"{year}-01-01",
                    "year_end_date": f"{year}-12-31",
                }
            ).insert(ignore_permissions=True)

    # Party Type masters (dibutuhkan Payment Entry; skip-patch di fresh install)
    for party_type, account_type in (
        ("Customer", "Receivable"),
        ("Supplier", "Payable"),
        ("Employee", "Payable"),
    ):
        if not frappe.db.exists("Party Type", party_type):
            frappe.get_doc(
                {"doctype": "Party Type", "party_type": party_type, "account_type": account_type or None}
            ).insert(ignore_permissions=True)
    if not frappe.db.exists("Price List", "Standard Selling"):
        frappe.get_doc(
            {
                "doctype": "Price List",
                "price_list_name": "Standard Selling",
                "currency": "IDR",
                "selling": 1,
                "buying": 0,
            }
        ).insert(ignore_permissions=True)
    frappe.db.commit()


# ------------------------------------------------------------------ custom fields
CUSTOM_FIELDS = {
    "Opportunity": [
        dict(fieldname="ilife_product_code", label="Produk Diminati", fieldtype="Data"),
        dict(fieldname="ilife_purchase_type", label="Skema Pembelian", fieldtype="Select",
             options="Beli Putus\nCicilan\nSubscription"),
        dict(fieldname="ilife_tenure", label="Tenor (Tahun)", fieldtype="Select", options="\n3\n5\n7"),
        dict(fieldname="ilife_include_subscription", label="Subscription On-Demand", fieldtype="Check"),
        dict(fieldname="ilife_consultation_note", label="Catatan Konsultasi", fieldtype="Small Text"),
        dict(fieldname="ilife_email", label="i-Life Email", fieldtype="Data"),
        dict(fieldname="ilife_customer_name", label="i-Life Customer Name", fieldtype="Data"),
        dict(fieldname="ilife_sign_url", label="Sign URL", fieldtype="Small Text"),
    ],
    "Quotation": [
        dict(fieldname="ilife_opportunity", label="i-Life Opportunity", fieldtype="Link",
             options="Opportunity"),
        dict(fieldname="ilife_sign_url", label="Link Tanda Tangan", fieldtype="Data",
             options="URL", read_only=1, in_list_view=1,
             description="Link customer (storefront Next.js) - tinggal copy & kirim"),
        dict(fieldname="ilife_email", label="i-Life Email", fieldtype="Data"),
        dict(fieldname="ilife_customer_name", label="i-Life Customer Name", fieldtype="Data"),
        dict(fieldname="ilife_purchase_type", label="Skema Pembelian", fieldtype="Select",
             options="Beli Putus\nCicilan\nSubscription", default="Beli Putus"),
        dict(fieldname="ilife_tenure", label="Tenor (Tahun)", fieldtype="Select", options="\n3\n5\n7"),
        dict(fieldname="ilife_include_subscription", label="Subscription On-Demand", fieldtype="Check"),
        dict(fieldname="ilife_consultation_note", label="Catatan Konsultasi", fieldtype="Small Text"),
        dict(fieldname="ilife_flow_status", label="i-Life Flow Status", fieldtype="Select",
             options="Konsultasi\nMenunggu Tanda Tangan\nDitandatangani\nMenunggu Pembayaran\nLunas"),
        dict(fieldname="ilife_sign_token", label="Sign Token", fieldtype="Data"),
        dict(fieldname="ilife_token_expiry", label="Token Expiry", fieldtype="Datetime"),
        dict(fieldname="ilife_signer_name", label="Signer Name", fieldtype="Data"),
        # Fieldtype "Signature" = electronic signature native Frappe/ERPNext
        # (docs.frappe.io/erpnext/electronic-signature): canvas jSignature di desk,
        # nilai tersimpan sebagai data URL (base64 png).
        dict(fieldname="ilife_signature", label="Signature", fieldtype="Signature"),
        dict(fieldname="ilife_signature_hash", label="Signature Hash", fieldtype="Data"),
        dict(fieldname="ilife_signed_at", label="Signed At", fieldtype="Datetime"),
        dict(fieldname="ilife_signer_ip", label="Signer IP", fieldtype="Data"),
        dict(fieldname="ilife_signer_user_agent", label="Signer UA", fieldtype="Small Text"),
    ],
    "Sales Order": [
        dict(fieldname="ilife_quotation", label="i-Life Quotation", fieldtype="Link",
             options="Quotation"),
        dict(fieldname="ilife_delivery_note", label="i-Life Delivery Note", fieldtype="Link",
             options="Delivery Note"),
        # pengganti ilife_include_subscription: menandai order ini langganan
        # (layanan) atau pembelian produk. Diisi otomatis saat SO dibuat.
        dict(fieldname="is_subscription", label="Subscription Order", fieldtype="Check",
             read_only=1, in_list_view=1,
             description="1 = order langganan/layanan, 0 = pembelian produk"),
        dict(fieldname="ilife_purchase_type", label="Skema Pembelian", fieldtype="Select",
             options="Beli Putus\nCicilan\nSubscription", read_only=1, in_list_view=1),
        dict(fieldname="ilife_tenure", label="Tenor (Tahun)", fieldtype="Select",
             options="\n3\n5\n7", read_only=1, in_list_view=1),
        dict(fieldname="ilife_subscription", label="i-Life Subscription", fieldtype="Link",
             options="Subscription", read_only=1),
        dict(fieldname="ilife_done", label="i-Life Done", fieldtype="Check", read_only=1),
        dict(fieldname="ilife_snap_token", label="Snap Token", fieldtype="Data"),
        dict(fieldname="ilife_midtrans_order_id", label="Midtrans Order ID", fieldtype="Data"),
        dict(fieldname="ilife_payment_status", label="Payment Status", fieldtype="Select",
             options="\nPending\nSettlement\nCapture\nMock\nFailed"),
    ],
    "Subscription": [
        # link ke Sales Order asal -> dipakai utk idempotensi & status customer
        dict(fieldname="ilife_sales_order", label="i-Life Sales Order", fieldtype="Link",
             options="Sales Order", read_only=1, in_list_view=1),
    ],
    "Payment Request": [
        dict(fieldname="ilife_snap_token", label="Snap Token", fieldtype="Data"),
        dict(fieldname="ilife_midtrans_order_id", label="Midtrans Order ID", fieldtype="Data"),
        dict(fieldname="ilife_gross_amount", label="Gross Amount", fieldtype="Currency"),
    ],
    "Item": [
        dict(fieldname="ilife_product_type", label="Product Type", fieldtype="Select",
             options="Product\nSubscription", default="Product"),
        dict(fieldname="ilife_subscription_price", label="Subscription Price / Year",
             fieldtype="Currency", default=SUBSCRIPTION_PRICE),
        dict(fieldname="ilife_warranty_years", label="Warranty (Years)", fieldtype="Int",
             default=WARRANTY_YEARS),
        dict(fieldname="ilife_plans", label="Installment Plans", fieldtype="Table",
             options="ILF Installment Plan"),
    ],
}


def create_custom_fields():
    _repair_link_filters()
    for doctype, fields in CUSTOM_FIELDS.items():
        for df in fields:
            cf_name = f"{doctype}-{df['fieldname']}"
            if frappe.db.exists("Custom Field", cf_name):
                continue
            cf = frappe.get_doc(
                {"doctype": "Custom Field", "dt": doctype, "insert_after": "", **df}
            )
            # frappe 15.130 regresi: validate_fields_for_doctype selalu gagal pada
            # field core 'Variant Of' (link_filters) -> skip validasi global,
            # schema sync di on_update tetap berjalan.
            cf.flags.ignore_validate = 1
            cf.insert(ignore_permissions=True)
    frappe.db.commit()


def sync_custom_fields():
    """Sinkronkan properti custom field yang SUDAH ada (idempotent).

    Dipakai saat upgrade app pada site lama: mis. ilife_signature berubah dari
    "Attach Image" -> "Signature" (electronic signature native, lihat
    docs.frappe.io/erpnext/electronic-signature) dan ilife_sign_url menjadi
    kolom list view. Aman dipanggil berulang.

    Catatan: memakai db.set_value + updatedb (bukan doc.save) karena
    get_diff() di frappe 15.130 gagal saat fieldtype ikut berubah.
    """
    changed = []
    touched = set()
    for doctype, fields in CUSTOM_FIELDS.items():
        for df in fields:
            cf_name = f"{doctype}-{df['fieldname']}"
            if not frappe.db.exists("Custom Field", cf_name):
                continue
            keys = [k for k in df if k != "fieldname"]
            current = frappe.db.get_value("Custom Field", cf_name, keys, as_dict=True) or {}
            updates = {
                key: df[key]
                for key in keys
                if (current.get(key) if isinstance(current, dict) else getattr(current, key, None))
                != df[key]
            }
            if not updates:
                continue
            frappe.db.set_value("Custom Field", cf_name, updates)
            changed.append(cf_name)
            touched.add(doctype)

    frappe.db.commit()
    for doctype in touched:
        frappe.clear_cache(doctype=doctype)
        frappe.db.updatedb(doctype)
    if changed:
        print("custom field disinkronkan:", ", ".join(changed))
    return changed


def backfill_sign_urls():
    """Isi ilife_sign_url absolut (storefront) utk dokumen lama yang hanya punya
    token / link relatif. Idempotent."""
    from ilife_orders.ilife.utils import sign_page_url

    for row in frappe.get_all(
        "Quotation",
        filters={"ilife_sign_token": ["is", "set"]},
        fields=["name", "ilife_sign_token", "ilife_sign_url"],
    ):
        token = (row.ilife_sign_token or "").strip()
        if not token:
            continue
        url = sign_page_url(token)
        if row.ilife_sign_url != url:
            frappe.db.set_value("Quotation", row.name, "ilife_sign_url", url, update_modified=False)
    frappe.db.commit()


def migrate_sales_order_flags():
    """Hapus field lama `ilife_include_subscription` di Sales Order dan isi
    kolom pengganti: is_subscription / ilife_purchase_type / ilife_tenure.

    Kolom baru membuat sales rep langsung tahu order ini pembelian produk
    (Beli Putus / Cicilan N tahun) atau langganan. Idempotent."""
    deprecated = "Sales Order-ilife_include_subscription"
    if frappe.db.exists("Custom Field", deprecated):
        frappe.delete_doc("Custom Field", deprecated, force=True, ignore_permissions=True)
        frappe.db.commit()

    if not frappe.db.has_column("Sales Order", "is_subscription"):
        return  # custom field belum ter-sync, jalankan create_custom_fields dulu

    for row in frappe.get_all(
        "Sales Order",
        fields=["name", "ilife_quotation", "is_subscription", "ilife_purchase_type", "ilife_tenure"],
        limit_page_length=0,
    ):
        quotation = (
            frappe.get_doc("Quotation", row.ilife_quotation) if row.ilife_quotation else None
        )
        items = (
            frappe.get_all(
                "Sales Order Item", filters={"parent": row.name}, pluck="item_code"
            )
            if not quotation
            else [i.item_code for i in quotation.items]
        )
        item_is_subscription = any(
            frappe.db.get_value("Item", code, "ilife_product_type") == "Subscription"
            for code in (items or [])
            if code
        )
        purchase_type = (
            (quotation.ilife_purchase_type if quotation else None)
            or ("Subscription" if item_is_subscription else "Beli Putus")
        )
        is_subscription = 1 if (purchase_type == "Subscription" or item_is_subscription) else 0
        tenure = (quotation.ilife_tenure if quotation else "") or ""
        updates = {}
        if int(row.is_subscription or 0) != is_subscription:
            updates["is_subscription"] = is_subscription
        if (row.ilife_purchase_type or "") != purchase_type:
            updates["ilife_purchase_type"] = purchase_type
        if (row.ilife_tenure or "") != (tenure or ""):
            updates["ilife_tenure"] = tenure
        if updates:
            frappe.db.set_value("Sales Order", row.name, updates, update_modified=False)
    frappe.db.commit()


def _patch_link_filters_validation():
    pass


def _patch_link_filters_validation():
    """Regresi frappe 15.130: meta link_filters sudah di-parse jadi LIST, lalu
    validate_link_filters memanggil json.loads(list) -> selalu gagal.
    Wrapper: skip validasi utk nilai yang sudah ter-parse."""
    from frappe.core.doctype.doctype import doctype as doctype_module

    original = doctype_module.validate_link_filters

    def safe_validate_link_filters(docfield):
        value = docfield.get("link_filters")
        if isinstance(value, (list, dict)):
            return
        return original(docfield)

    doctype_module.validate_link_filters = safe_validate_link_filters


def _repair_link_filters():
    """frappe 15.130 / erpnext 15.128: link_filters bisa tersimpan sebagai python
    repr (single-quote) bukan JSON -> validate_fields_for_doctype gagal
    ("Invalid Filters for field Variant Of") saat insert Custom Field di Item.
    Normalisasi ke JSON valid. Idempotent."""
    import ast
    import json

    for table in ("tabDocField", "tabCustom Field"):
        rows = frappe.db.sql(
            f"SELECT name, link_filters::text AS link_filters FROM `{table}` "
            "WHERE link_filters IS NOT NULL",
            as_dict=True,
        )
        for row in rows:
            value = row.link_filters
            if not isinstance(value, str):
                continue
            try:
                json.loads(value)
                continue  # sudah JSON valid
            except ValueError:
                pass
            try:
                normalized = json.dumps(ast.literal_eval(value))
            except (ValueError, SyntaxError):
                continue
            frappe.db.sql(
                f"UPDATE `{table}` SET link_filters = %s WHERE name = %s",
                (normalized, row.name),
            )
    frappe.db.commit()
    for doctype in {d for d, _ in CUSTOM_FIELDS.items()}:
        frappe.clear_cache(doctype=doctype)


def create_mode_of_payment():
    """Mode of Payment 'Midtrans' + akun settlement utk Payment Entry (pemasukan).
    COA bisa apa saja (standard / Indonesia bernomor) -> deteksi dinamis."""
    company = get_company_name()
    if not company:
        return
    abbr = frappe.db.get_value("Company", company, "abbr")
    settlement, receivable = get_payment_accounts(company, abbr)
    if not frappe.db.exists("Mode of Payment", "Midtrans"):
        frappe.get_doc(
            {
                "doctype": "Mode of Payment",
                "mode_of_payment": "Midtrans",
                "enabled": 1,
                "accounts": [{"company": company, "default_account": settlement}],
            }
        ).insert(ignore_permissions=True)
    frappe.db.commit()


def get_payment_accounts(company: str, abbr: str = None) -> tuple[str, str]:
    """(settlement_account, receivable_account) untuk Payment Entry pemasukan."""
    if not abbr:
        abbr = frappe.db.get_value("Company", company, "abbr")
    settlement = frappe.db.exists("Account", f"Midtrans Settlement - {abbr}")
    if not settlement:
        kas_group = frappe.db.get_value(
            "Account",
            {"company": company, "is_group": 1, "account_name": ["like", "%Kas%"]},
            "name",
        ) or frappe.db.get_value(
            "Account", {"company": company, "root_type": "Asset", "is_group": 1}, "name"
        )
        acc = frappe.get_doc(
            {
                "doctype": "Account",
                "account_name": "Midtrans Settlement",
                "account_type": "Bank",
                "parent_account": kas_group,
                "company": company,
            }
        )
        acc.insert(ignore_permissions=True)
        settlement = acc.name
    receivable = frappe.db.get_value(
        "Account",
        {"company": company, "account_type": "Receivable", "is_group": 0},
        "name",
    )
    if not receivable:
        receivable = frappe.db.get_value(
            "Account",
            {
                "company": company,
                "root_type": "Asset",
                "is_group": 0,
                "account_name": ["like", "%iutang%"],
            },
            "name",
        )
        if receivable:
            frappe.db.set_value("Account", receivable, "account_type", "Receivable")
    return settlement, receivable


# ------------------------------------------------------------------ items & installments
def seed_products():
    """Item (native, stock) + Item Price + konfigurasi plan + Payment Terms Template
    (native installment schedule) + opening stock."""
    _ensure_master_data()
    create_custom_fields()
    company = get_company_name()
    warehouse = None
    if company:
        abbr = frappe.db.get_value("Company", company, "abbr")
        warehouse = _ensure_warehouse(company, abbr)

    for p in PRODUCTS:
        plans_rows = [
            {
                "tenure_years": plan["tenure_years"],
                "down_payment": plan["down_payment"],
                "monthly_amount": plan["monthly_amount"],
            }
            for plan in p["plans"]
        ]
        if frappe.db.exists("Item", p["code"]):
            # konvergensi: item lama (mis. era app custom) disesuaikan ke konfigurasi native
            item = frappe.get_doc("Item", p["code"])
            item.item_group = "Products"
            item.is_stock_item = 0
            item.is_sales_item = 1
            item.ilife_subscription_price = SUBSCRIPTION_PRICE
            item.ilife_warranty_years = WARRANTY_YEARS
            item.set("ilife_plans", plans_rows)
            item.save(ignore_permissions=True)
        else:
            frappe.get_doc(
                {
                    "doctype": "Item",
                    "item_code": p["code"],
                    "item_name": p["item_name"],
                    "description": p["description"],
                    "item_group": "Products",
                    "stock_uom": "Unit",
                    "is_stock_item": 0,
                    "is_sales_item": 1,
                    "openings": (
                        [
                            {
                                "warehouse": warehouse,
                                "qty": STOCK_QTY,
                                "valuation_rate": p["outright_price"] * STOCK_RATE_FACTOR,
                            }
                        ]
                        if warehouse
                        else []
                    ),
                    "ilife_subscription_price": SUBSCRIPTION_PRICE,
                    "ilife_warranty_years": WARRANTY_YEARS,
                    "ilife_plans": plans_rows,
                }
            ).insert(ignore_permissions=True)
        if not frappe.db.exists(
            "Item Price", {"item_code": p["code"], "price_list": "Standard Selling"}
        ):
            frappe.get_doc(
                {
                    "doctype": "Item Price",
                    "item_code": p["code"],
                    "price_list": "Standard Selling",
                    "price_list_rate": p["outright_price"],
                    "currency": "IDR",
                }
            ).insert(ignore_permissions=True)
        for plan in p["plans"]:
            _ensure_payment_terms_template(
                p["code"], plan["tenure_years"], plan["down_payment"], plan["monthly_amount"]
            )
    frappe.db.commit()


def _ensure_warehouse(company: str, abbr: str) -> str | None:
    if frappe.db.exists("Warehouse", f"Stores - {abbr}"):
        return f"Stores - {abbr}"
    parent = frappe.db.exists("Warehouse", f"All Warehouses - {abbr}")
    if not parent:
        if not frappe.db.exists("Warehouse", f"All Warehouses - {abbr}"):
            return None  # struktur gudang tidak standar; skip opening stock
    frappe.get_doc(
        {
            "doctype": "Warehouse",
            "warehouse_name": "Stores",
            "warehouse_group": f"All Warehouses - {abbr}",
            "company": company,
        }
    ).insert(ignore_permissions=True)
    return f"Stores - {abbr}"


def _ensure_payment_terms_template(item_code: str, tenure: int, dp: float, monthly: float):
    """Template Payment Terms native per produk+tenor: DP hari-0 + cicilan bulanan
    (installment schedule). Portion dihitung dari angka riil tiap produk."""
    total = dp + monthly * 12 * tenure
    template = f"i-Life Cicilan {tenure} Tahun ({item_code})"

    portions = [dp / total * 100]
    per = monthly / total * 100
    portions += [per] * (12 * tenure - 1)
    portions.append(100 - sum(portions))  # presisi penuh: schedule amount jatuh tepat di DP/monthly

    rows = [
        {
            "doctype": "Payment Terms Template Detail",
            "payment_term": _ensure_payment_term("Uang Muka ILF", "Day(s) after invoice date", 0, 0),
            "invoice_portion": portions[0],
            "due_date_based_on": "Day(s) after invoice date",
            "credit_days": 0,
        }
    ]
    for m in range(1, 12 * tenure):
        rows.append(
            {
                "doctype": "Payment Terms Template Detail",
                "payment_term": _ensure_payment_term(
                    f"Cicilan ILF Bulan {m}", "Month(s) after the end of the invoice month", 0, m
                ),
                "invoice_portion": portions[m],
                "due_date_based_on": "Month(s) after the end of the invoice month",
                "credit_months": m,
            }
        )
    # cicilan terakhir membawa penyesuaian pembulatan (portions[-1])
    rows.append(
        {
            "doctype": "Payment Terms Template Detail",
            "payment_term": _ensure_payment_term(
                f"Cicilan ILF Bulan {12 * tenure}", "Month(s) after the end of the invoice month", 0, 12 * tenure
            ),
            "invoice_portion": portions[-1],
            "due_date_based_on": "Month(s) after the end of the invoice month",
            "credit_months": 12 * tenure,
        }
    )

    if frappe.db.exists("Payment Terms Template", template):
        # update detail rows lama (dibuat sebelum fix due_date_based_on)
        existing = frappe.get_doc("Payment Terms Template", template)
        for row, correct in zip(existing.terms, rows):
            for key, value in correct.items():
                if key != "doctype":
                    setattr(row, key, value)
        existing.save(ignore_permissions=True)
        return
    frappe.get_doc(
        {
            "doctype": "Payment Terms Template",
            "template_name": template,
            "terms": rows,
        }
    ).insert(ignore_permissions=True)


def _ensure_payment_term(name: str, due_date_based_on: str, credit_days: int, credit_months: int) -> str:
    if frappe.db.exists("Payment Term", name):
        term = frappe.get_doc("Payment Term", name)
        if term.due_date_based_on != due_date_based_on or int(term.credit_months or 0) != int(credit_months):
            term.due_date_based_on = due_date_based_on
            term.credit_days = credit_days
            term.credit_months = credit_months
            term.save(ignore_permissions=True)
        return name
    frappe.get_doc(
        {
            "doctype": "Payment Term",
            "payment_term_name": name,
            "due_date_based_on": due_date_based_on,
            "credit_days": credit_days,
            "credit_months": credit_months,
            "invoice_portion": 0,
        }
    ).insert(ignore_permissions=True)
    return name


def seed_subscription_plan():
    """Item layanan + Subscription Plan native (servis filter on-demand 1.5jt/thn)."""
    _ensure_master_data()
    if frappe.db.exists("Item", "SVC-FILTER"):
        frappe.db.set_value("Item", "SVC-FILTER", "ilife_product_type", "Subscription")
    if not frappe.db.exists("Item", "SVC-FILTER"):
        frappe.get_doc(
            {
                "doctype": "Item",
                "item_code": "SVC-FILTER",
                "item_name": "Layanan Servis Filter On-Demand",
                "description": "Servis filter + pembersihan unit on-demand, dijadwalkan 1x per tahun.",
                "item_group": "Products",
                "ilife_product_type": "Subscription",
                "stock_uom": "Unit",
                "is_stock_item": 0,
                "is_sales_item": 1,
            }
        ).insert(ignore_permissions=True)
    if not frappe.db.exists("Item Price", {"item_code": "SVC-FILTER", "price_list": "Standard Selling"}):
        frappe.get_doc(
            {
                "doctype": "Item Price",
                "item_code": "SVC-FILTER",
                "price_list": "Standard Selling",
                "price_list_rate": SUBSCRIPTION_PRICE,
                "currency": "IDR",
            }
        ).insert(ignore_permissions=True)
    if not frappe.db.exists("Subscription Plan", "i-Life Servis Filter On-Demand"):
        frappe.get_doc(
            {
                "doctype": "Subscription Plan",
                "plan_name": "i-Life Servis Filter On-Demand",
                "item": "SVC-FILTER",
                "currency": "IDR",
                "price_determination": "Fixed Rate",
                "cost": SUBSCRIPTION_PRICE,
                "billing_interval": "Month",
                "billing_interval_count": 12,
            }
        ).insert(ignore_permissions=True)
    frappe.db.commit()


def ensure_pg_if_functions():
    """erpnext 15.128 memakai fungsi MySQL IF() di query stock/outstanding.
    PostgreSQL tidak punya -> buat shim di database site (idempotent).
    Koneksi bench adalah superuser postgres -> berhak CREATE FUNCTION."""
    statements = [
        "CREATE OR REPLACE FUNCTION if(condition boolean, true_val numeric, false_val numeric) RETURNS numeric AS $$ SELECT CASE WHEN condition THEN true_val ELSE false_val END $$ LANGUAGE sql IMMUTABLE",
        "CREATE OR REPLACE FUNCTION if(condition boolean, true_val integer, false_val integer) RETURNS integer AS $$ SELECT CASE WHEN condition THEN true_val ELSE false_val END $$ LANGUAGE sql IMMUTABLE",
        "CREATE OR REPLACE FUNCTION if(condition boolean, true_val double precision, false_val double precision) RETURNS double precision AS $$ SELECT CASE WHEN condition THEN true_val ELSE false_val END $$ LANGUAGE sql IMMUTABLE",
        "CREATE OR REPLACE FUNCTION if(condition boolean, true_val text, false_val text) RETURNS text AS $$ SELECT CASE WHEN condition THEN true_val ELSE false_val END $$ LANGUAGE sql IMMUTABLE",
        "CREATE OR REPLACE FUNCTION if(condition integer, true_val numeric, false_val numeric) RETURNS numeric AS $$ SELECT CASE WHEN condition <> 0 THEN true_val ELSE false_val END $$ LANGUAGE sql IMMUTABLE",
        "CREATE OR REPLACE FUNCTION if(condition integer, true_val integer, false_val integer) RETURNS integer AS $$ SELECT CASE WHEN condition <> 0 THEN true_val ELSE false_val END $$ LANGUAGE sql IMMUTABLE",
        "CREATE OR REPLACE FUNCTION if(condition integer, true_val double precision, false_val double precision) RETURNS double precision AS $$ SELECT CASE WHEN condition <> 0 THEN true_val ELSE false_val END $$ LANGUAGE sql IMMUTABLE",
        "CREATE OR REPLACE FUNCTION if(condition integer, true_val text, false_val text) RETURNS text AS $$ SELECT CASE WHEN condition <> 0 THEN true_val ELSE false_val END $$ LANGUAGE sql IMMUTABLE",
        "CREATE OR REPLACE FUNCTION concat(variadic text[]) RETURNS text AS $$ SELECT array_to_string(args, '') $$ LANGUAGE sql IMMUTABLE",
    ]
    results = []
    for stmt in statements:
        try:
            frappe.db.savepoint("ilife_pg_fn")
            frappe.db.sql(stmt)
            frappe.db.release_savepoint("ilife_pg_fn")
            results.append("ok")
        except Exception:
            frappe.db.rollback(save_point="ilife_pg_fn")
            results.append("skipped")
    print("pg fn shim:", results)  # debug visible saat dipanggil manual


def create_website_theme():
    """Website Theme biru i-Life utk halaman website/login + set sebagai default."""
    import os

    css_path = os.path.join(
        os.path.dirname(os.path.dirname(frappe.get_app_path("ilife_orders"))),
        "public", "css", "ilife_theme.css",
    )
    css = open(css_path).read() if os.path.exists(css_path) else ""

    if not frappe.db.exists("Color", "i-Life Blue"):
        frappe.get_doc(
            {"doctype": "Color", "__newname": "i-Life Blue", "color": "#00A0E3"}
        ).insert(ignore_permissions=True)

    if not frappe.db.exists("Website Theme", "i-Life Blue"):
        frappe.get_doc(
            {
                "doctype": "Website Theme",
                "theme": "i-Life Blue",
                "custom": 1,
                "primary_color": "i-Life Blue",
                "custom_scss": css,
            }
        ).insert(ignore_permissions=True)
    else:
        tpl = frappe.get_doc("Website Theme", "i-Life Blue")
        tpl.custom = 1
        tpl.primary_color = "i-Life Blue"
        tpl.save(ignore_permissions=True)

    ws = frappe.get_single("Website Settings")
    if ws.website_theme != "i-Life Blue":
        ws.website_theme = "i-Life Blue"
        ws.save(ignore_permissions=True)
    frappe.db.commit()


ILIFE_WORKSPACES = {"Home", "Accounting", "CRM", "Selling", "Stock", "Users", "ERPNext Settings"}


def configure_sidebar():
    """Sembunyikan workspace non-esensial dari sidebar desk (masih bisa diakses via URL)."""
    for name in frappe.get_all("Workspace", filters={"public": 1}, pluck="name"):
        if name not in ILIFE_WORKSPACES:
            frappe.db.set_value("Workspace", name, "public", 0)
    frappe.db.commit()


def seed_data_compat():
    """Entry point lama (patch/compose) - jalankan semua seed idempotent."""
    setup_demo_company()
    seed_products()
    create_custom_fields()
    sync_custom_fields()
    migrate_sales_order_flags()
    create_mode_of_payment()
