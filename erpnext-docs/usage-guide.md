# Panduan Penggunaan Aplikasi i-Life

Panduan operasional harian: apa yang harus diisi/klik di **Next.js (customer)**, **ERPNext Desk (sales rep & admin)**, dan **Midtrans**.

> Konvensi akses: Desk ERPNext di `http://ilife-management.local:8006` (login `Administrator` / `admin`), Storefront di `http://localhost:3000`.

---

## 1. Customer — mengajukan konsultasi (Next.js)

1. Buka `http://localhost:3000` → lihat daftar produk (Beli Putus / Cicilan 3-5-7 thn).
2. Klik **"Ajukan Konsultasi"** pada produk pilihan.
3. Isi form:
   - **Produk** (dropdown), **Skema Pembelian** (Beli Putus / Cicilan), **Tenor** (3/5/7 thn — muncul jika Cicilan)
   - Opsi **subscription on-demand** Rp1.500.000/tahun (hanya muncul untuk produk non-subscription)
   - **Nama Lengkap**, **Email** (wajib), No. HP, Alamat, Catatan
4. Klik **"Ajukan Konsultasi"** → muncul konfirmasi dengan nomor permintaan (`CRM-OPP-2026-…`).
5. Pantau status di **"Lihat Status"** / halaman `/status` (nomor permintaan + email).

> Di tahap ini **belum ada tanda tangan/pembayaran** — menunggu sales rep di ERPNext.

---

## 2. Sales Rep — menangani di ERPNext Desk

1. Buka Desk → sidebar **CRM** → daftar **Lead** / **Opportunity**.
2. Buka Opportunity dari customer (ada catatan konsultasi + produk diminati).
3. Klik tombol **"Buat Quotation & Link Sign"** (tombol kustom i-Life di form Opportunity).
   - Sistem membuat **Quotation** lengkap: item, harga sesuai skema pilihan customer, dan
     **Payment Schedule** (DP + cicilan bulanan) otomatis dari Payment Terms Template.
4. Quotation terbentuk (draft). Sales rep bisa **menyesuaikan** rate/catatan bila perlu, lalu
   klik **"Buat Link Tanda Tangan"** (tombol di form Quotation).
5. Sistem menampilkan **link tanda tangan** — bagikan ke customer via WhatsApp/email:
   `http://ilife-management.local:8006/sign/<token>`
6. Setelah customer menandatangani: status quotation berubah **Ditandatangani** dan
   **Sales Order** otomatis terbentuk (status: To Deliver and Bill).

> Untuk penawaran manual lain (tanpa customer website): buat **Quotation** biasa dari menu
> Selling → isi item → tombol "Buat Link Tanda Tangan" yang sama bisa dipakai.

---

## 3. Customer — menandatangani & membayar (Next.js)

1. Buka link `/sign/<token>` yang diterima. Review perjanjian + jadwal pembayaran.
2. Gambar tanda tangan di canvas → isi nama → **"Tanda Tangani Perjanjian"**.
   → Status quotation: **Ditandatangani** (Sales Order resmi terbentuk).
3. Klik **"Bayar Sekarang"** → popup **Midtrans Snap** terbuka (DP utk Cicilan /
   harga penuh utk Beli Putus).
4. Selesaikan pembayaran di Midtrans → halaman menampilkan **Pembayaran diterima**.
5. Cek status kapan saja di `/status`: timeline, jadwal cicilan, subscription.

> **Mock mode**: jika keys Midtrans belum diisi, tombol Bayar akan mensimulasikan
> settlement — berguna untuk demo tanpa internet.

---

## 4. Admin — penagihan lanjutan & delivery (ERPNext Desk)

Setelah customer **Paid** (Payment Entry otomatis terbentuk di Accounting):

1. Buka **Selling → Sales Order** (status: *To Deliver and Bill*, `advance_paid` terisi).
2. Klik **"Start Delivery"** → Delivery Note draft dibuat (packaging).
3. Klik **"Complete Delivery"** → Delivery Note di-submit (deliver complete)
   → pesanan **Done**:
   - **Subscription** aktif otomatis (bila customer memilih on-demand service):
     ter-link ke Customer, invoice rekurring tahunan dibuat oleh ERPNext.
   - **Jadwal cicilan** tetap tercatat di Sales Order (Payment Schedule).
4. Untuk penagihan cicilan bulanan berikutnya: buat **Sales Invoice** dari Sales Order
   per jatuh tempo, atau catat pembayaran manual dengan **Payment Entry** (mode:
   Midtrans/Bank) dan alokasikan ke Sales Order.

---

## 5. Admin — Accounting (menu Accounting)

- **Payment Entry** otomatis (dari Midtrans) tercatat di **Receivables**.
- **Profit & Loss / Financial Reports** aman dibuka (shim PostgreSQL sudah dipasang).
- **Subscription Management → Subscription Plan** berisi plan
  `i-Life Servis Filter On-Demand` (SVC-FILTER, 12 bulan, Rp1.500.000).

---

## 6. Konfigurasi Midtrans (sekali di awal)

### ERPNext (server-side)
- **Via docker compose**: isi di `erpnext-stack/.env`:
  ```
  MIDTRANS_SERVER_KEY=SB-Mid-server-xxxxxxxx
  MIDTRANS_CLIENT_KEY=SB-Mid-client-xxxxxxxx
  ```
  lalu `docker compose up -d` (configurator menulisnya ke site config).
- **Via bench native**:
  ```bash
  bench --site ilife-management.local set-config midtrans_server_key "SB-Mid-server-xxx"
  bench --site ilife-management.local set-config midtrans_client_key "SB-Mid-client-xxx"
  ```
- Untuk production ganti prefix `SB-Mid-` → `Mid-server-` / `Mid-client-` dan set
  `midtrans_is_production`.

### Midtrans Dashboard (SAP)
1. **Settings → Configuration → Payment Notification URL**:
   `https://<domain-publik>/api/method/ilife_orders.api.payments.midtrans_webhook`
   (localhost tidak bisa menerima webhook → gunakan ngrok/cloudflared untuk demo publik;
   tanpa itu, sistem memakai fallback Status API + mock mode).
2. Keys Sandbox/Production sesuai environment.

### Next.js (client-side)
- `nextjs-app/.env.local` (native) atau `.env` + variable compose (docker):
  ```
  NEXT_PUBLIC_MIDTRANS_CLIENT_KEY=SB-Mid-client-xxxxxxxx
  NEXT_PUBLIC_MIDTRANS_SNAP_URL=https://app.sandbox.midtrans.com/snap/snap.js
  ```

**Perilaku otomatis**:
- Keys kosong → **mock mode** (tombol Bayar mensimulasikan settlement).
- Keys terisi → Snap popup asli; settlement dikonfirmasi via webhook /
  Status API (`confirm_payment`).

---

## 7. Ringkasan status

```
Opportunity (ajukan konsultasi) → Lead (sales rep menangani)
→ Signed (e-sign) → Payment Pending (bon + Snap)
→ Paid (Payment Entry) → Delivery (DN draft)
→ Done (DN submit + Subscription aktif + jadwal cicilan)
```
