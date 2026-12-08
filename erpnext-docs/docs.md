# i-Life — Sales Order, Electronic Signature & Payment Management System

Implementation documentation for the technical test.
Stack: **Next.js customer-facing storefront** + **ERPNext (Frappe v15, native doctypes)** + **Midtrans** payments + **PostgreSQL/Redis** via a frappe_docker-style compose stack.

- ERD: see [erd.md](./erd.md) (Mermaid — renders directly on GitHub/GitLab)
- Locked requirements source: `defining-requirement.txt`

---

## 1. Understanding of the business requirements

What I read from the requirement is an **opportunity-to-deal management** problem, where the most important part is the **integration test from the customer-facing application into ERPNext**.

The business sells water purifiers with two purchase schemes:

- **Beli Putus** — buy the product outright.
- **Installment** over **3/5/7 years**, which includes a routine **filter-service package** and **full warranty** for the whole tenure.
- Optionally, an **on-demand filter & service subscription** at **Rp 1,500,000 / year**.

The customer interaction starts on a customer-facing website (Next.js): the customer **files a consultation request** (product of interest, preferred scheme, contact details). Inside ERPNext, this lands as a **Lead + Opportunity** that a **sales representative** works on (opportunity management): the rep reviews the request, prepares the **quotation**, and shares an **electronic-signature link**. Once the customer signs the agreement, the deal continues: pre-payment bill → online payment → delivery → done. For installment deals, "done" means an **ongoing installment schedule** plus (optionally) an **active service subscription** — both of which must live in ERPNext records.

So the essential integration chain is:

```
Next.js (customer) → ERPNext (sales rep) → signed → paid → delivered → done
```

## 2. Proposed business workflow and logic

**Design principle: use the ERPNext doctypes that already exist. Custom code only where ERPNext has no answer — the Midtrans adapter and the e-signature flow.**

### Doctype mapping

| Business concept | Native ERPNext doctype | Custom additions |
|---|---|---|
| Product catalog | **Item** + **Item Price** | subscription price, warranty years, installment plans (child table) |
| Installment scheme 3/5/7 years | **Payment Terms Template / Payment Term** | portions computed from real DP/monthly amounts |
| Consultation request | **Lead** + **Opportunity** (`Consultation` type) | product interest, preferred scheme, note, email (custom fields) |
| Quotation & signing | **Quotation** (on the Lead) | sign token, signer name, signature image, SHA-256 hash, IP/UA audit |
| Order | **Sales Order** (created from Quotation on signing) | link fields, Midtrans order id, payment status |
| Installment list | **Payment Schedule** (native, generated from the template) | — |
| Pre-payment bill | **Payment Request** | snap token, Midtrans order id, gross amount |
| Incoming payment | **Payment Entry** (Accounting) | created automatically on settlement |
| Delivery | **Delivery Note** (Stock) | link stored on the Sales Order |
| On-demand service subscription | **Subscription + Subscription Plan** (yearly, SVC-FILTER item) | — |
| Sales rep assignment | Lead owner / Opportunity ownership (native CRM) | — |

### Status machine

```
Opportunity ──► Lead ──► Signed ──► Payment Pending ──► Paid ──► Delivery ──► Done
(ajukan         (sales rep   (customer      (bon/pre-payment  (Midtrans  (packaging,  (deliver
 konsultasi)     buat quota-  e-sign via     bill + Snap       settle)    DN draft)    complete =
                 tion + link) token link)    token)                       + advance)   Done)
Cancelled allowed while: Opportunity / Lead / Signed / Payment Pending
```

- "Done" for a **Beli Putus** order is simply completion of delivery.
- "Done" for an **installment** order additionally means the recurring obligations are recorded: the **Payment Schedule** rows (installment list) plus an **active Subscription**.

### End-to-end flow

1. Customer opens the storefront, picks a product and scheme, and **files a consultation request**.
2. ERPNext receives it as **Lead + Opportunity** (`Consultation`). The assigned sales rep sees it in CRM.
3. The sales rep clicks **"Buat Quotation & Link Sign"** on the Opportunity — the app builds a Quotation from the customer's preferred scheme (items, DP + monthly rates via the Payment Terms Template) and generates a one-time **sign link**.
4. The customer reviews the agreement (with the full payment schedule) and **e-signs** on the link page.
5. On signing: the Quotation is submitted (**Signed**) and a **Sales Order** is created with the native installment schedule.
6. The system creates a **Payment Request** (pre-payment bill) and a **Midtrans Snap** token; the customer pays.
7. Settlement (webhook / status confirmation) creates a **Payment Entry** (incoming money in Accounting) and marks the order **Paid**.
8. Sales ops starts delivery (**Delivery Note** draft); completing delivery submits the note — **Done** — and activates the **Subscription** if opted in.

## 3. Database structure and entity relationships

The data model **is** ERPNext's — the glue app adds only custom fields (prefixed `ilife_`) and one configuration child table. This keeps the ERP as the single source of truth and the integration testable with standard ERP tooling.

The full Mermaid ERD (entities, key fields, relationships, runtime infrastructure diagram, and a sequence diagram) is maintained separately: **[erd.md](./erd.md)**.

Summary of the relationship chain:

```
Lead 1—∞ Opportunity 1—0..1 Quotation 1—∞ Quotation Item
Lead 0..1—1 Customer (converted at signing)
Quotation 0..1—1 Sales Order 1—∞ Sales Order Item
Item 1—∞ ILF Installment Plan (config)
Item 1—∞ Item Price (Standard Selling)
Sales Order 1—∞ Payment Schedule (native installments)
Sales Order 0..1—1 Payment Request (DP bill)
Payment Request 0..1—1 Payment Entry (Midtrans settlement)
Sales Order 0..1—1 Delivery Note
Sales Order 0..1—1 Subscription ∞—1 Subscription Plan—1 Item (SVC-FILTER)
Quotation 0..1—∞ File (signature image, private)
```

Runtime topology: **Next.js → ERPNext (nginx → gunicorn) → PostgreSQL / Redis**, with Midtrans calling back into ERPNext (webhook) or being polled (status API). Custom fields added to native doctypes: Quotation (15), Opportunity (8), Sales Order (6), Payment Request (3), Item (3 + child table).

## 4. Important validations and considerations

**Workflow integrity**

- Status transitions are driven by real document events (quotation submitted = Signed; delivery note submitted = Done) — the UI timeline is derived, never hand-edited.
- The Quotation is immutable after sharing: the sign link is bound to a submitted-locked flow, and the signature is applied before any money moves.
- The customer can sign **only once**; the sign token is a 48-hex random value with a 3-day expiry; expired tokens flip the agreement to expired state.
- Payment is impossible before signing (no Payment Request exists before the quotation is submitted).
- The Midtrans settlement amount must exactly equal the pre-payment amount (down payment for installments, full price for Beli Putus).
- Payments are **idempotent**: duplicate webhooks or double-clicks never create a second Payment Entry or double-count `advance_paid`.

**Security & data exposure**

- Guest endpoints enforce ownership by matching the stored email; a wrong email returns a generic **404** (never reveals whether an order exists).
- Signature images are stored as private Files; the audit record keeps SHA-256(document + signer + IP + timestamp), IP and user agent.
- The Midtrans **server key never leaves ERPNext** — the storefront only holds the public client key. Webhooks verify `sha512(order_id + status_code + gross_amount + server_key)`.
- CORS is pinned to the storefront origin via `allow_cors`.

**Integration robustness**

- Fresh ERPNext installs skip core patches, leaving standard masters missing (Customer Group, Territory, Item Group, UOM, Price List, Party Type, Fiscal Year, Warehouse Type, Opportunity/Sales Stage, accounts). The app **self-provisions** everything it needs at install time and stays idempotent.
- ERPNext v15.128 + PostgreSQL has known MySQL-isms; the app ships compatibility shims (MySQL `IF()` function, outstanding-invoices fallback) instead of patching ERPNext core.
- ERPNext outages/degradation never block the customer journey: the storefront stores the request locally in ERPNext (native docs) and sync statuses are surfaced on documents.

**Known considerations (documented trade-offs)**

- v15 stock posting on PostgreSQL has core-level MySQL-isms, so items are provisioned non-stock to keep the flow fully working; moving to MariaDB (or a fixed ERPNext/PG combination) re-enables the Stock ledger without structural change — Items/Delivery Note are already stock-ready.
- Monthly installment collection beyond the DP is recorded in the Payment Schedule; an automated monthly collector (e.g. Midtrans recurring) rides the same records and is out of the 3-day scope.
- Webhooks need a public URL in local sandbox testing; the app therefore also supports client-side confirmation via the Midtrans status API and a full **mock mode** when keys are absent.
- Rate limiting on guest endpoints is a production TODO (tokens are high-entropy and single-purpose by design).

## 5. Technical approach and implementation decisions

**Stack:** Next.js 16 (App Router, TS) · ERPNext v15.130 / Frappe v15.130 · PostgreSQL 16 · Redis 6.2 ×3 · Midtrans Snap · Docker Compose (frappe_docker pattern).

1. **One glue app** (`ilife_orders`) instead of monkey-patching ERPNext: custom fields on native doctypes, two whitelisted API modules (guest customer API + sales-rep desk API), the Midtrans client, install-time self-provisioning, and PostgreSQL compatibility shims. No custom transactional doctypes — the business records are native.
2. **Customer app** talks only to whitelisted guest endpoints with token/email ownership checks; SSR fetches go through the compose **frontend nginx**, which injects `X-Frappe-Site-Name` (the official frappe_docker site-resolution mechanism).
3. **Midtrans adapter** is server-side only: Snap token creation inside ERPNext, settlement confirmed by webhook (signature-verified), by server-side status-API confirmation (`confirm_payment`, needed because localhost cannot receive webhooks), and by a **mock mode** that activates automatically when keys are absent — the test brief explicitly allows simulated payments.
4. **Compose follows the official frappe_docker pattern**: `configurator` (one-shot, writes common site config + `apps.txt`), `create-site` (one-shot, idempotent site provisioning), `backend` (gunicorn), `frontend` (nginx, publishes :8006), `websocket`, `queue-short`, `queue-long`, `scheduler`, plus our own PostgreSQL/Redis services and the Next.js service — all driven by `.env`. The custom image is `FROM frappe/erpnext:v15` with `payments` and `ilife_orders` baked in.
5. **One command** `docker compose up -d --build` provisions everything: infrastructure, a fully installed site (`ilife-management.local`), demo company, product Items, installment templates, Midtrans accounts, and the storefront.

**Key decisions & trade-offs**

| Decision | Why | Trade-off accepted |
|---|---|---|
| Native doctypes over custom transactional tables | test evaluates ERPNext integration skill; native docs bring validation, roles, numbering, reporting | more time spent on version quirks |
| Custom fields (not new doctypes) | keeps data on standard documents, upgrade-safe | field sprawl is bounded and prefixed `ilife_` |
| Payment Terms Template for installments | native Payment Schedule = the required "installment list" for free | portions must sum to 100% → last row absorbs rounding |
| Sign state on Quotation (custom fields) | the signed artifact IS the quotation; hash gives tamper evidence | signatures are images + hash, not PKI |
| Mock payment mode | brief allows it; demo works without internet/keys | real Sandbox flow needs keys in `.env` |
| PostgreSQL (vs MariaDB default) | requested stack in the workspace | stock-posting path has core MySQL-isms → items provisioned non-stock; swap to MariaDB re-enables ledger with no structural change |

## How to run

```bash
cd erpnext-stack
docker compose up -d --build
# ERPNext Desk : http://ilife-management.local:8006  (Administrator / admin)
#                (add "127.0.0.1 ilife-management.local" to /etc/hosts, or use localhost:8006)
# Storefront   : http://localhost:3000
```

## Demo script

1. Storefront → product list → **"Ajukan Konsultasi"** → fill scheme + contact → submit (Opportunity created).
2. Sales rep opens ERPNext Desk → Opportunity → **"Buat Quotation & Link Sign"** → copy the customer link.
3. Customer opens the link → reviews the agreement + payment schedule → draws signature → **Ditandatangani** (SO created).
4. "Bayar Sekarang" → settlement (mock or Sandbox Snap) → **Paid** (Payment Entry + `advance_paid`).
5. Desk: SO → Start Delivery (DN draft) → Complete Delivery → **Done** (Subscription active).
6. `/status` page → same lifecycle, installment schedule, subscription, by order number + email.

## Assumptions

- The sales rep shares the sign link manually (WhatsApp/email) — automated emailing is out of scope.
- Post-DP installments are tracked as schedule records; a recurring monthly collector would ride the same Payment Schedule.
- Subscription is billed yearly starting at delivery completion.
- Single-node dev stack: no TLS/replication; production hardening (rate limits, secrets management, backups) is noted but not implemented.
