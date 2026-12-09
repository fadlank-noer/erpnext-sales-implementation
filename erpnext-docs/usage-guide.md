# Panduan Penggunaan Aplikasi i-Life

Panduan operasional harian: apa yang harus diisi/klik di **Next.js (customer)**, **ERPNext Desk (sales rep & admin)**, dan **Midtrans**.

> Konvensi akses: Desk ERPNext di `http://ilife-management.local:8006` (login `Administrator` / `admin`), Storefront di `http://localhost:3000`.

---

## 1. Customer — mengajukan konsultasi (Next.js)

1. Buka `http://localhost:3000` → lihat daftar produk.
   - Produk fisik: **Beli Putus** / **Cicilan 3-5-7 thn**.
   - Produk layanan (mis. **SVC-FILTER** "Layanan Servis Filter On-Demand"):
     hanya **Subscription 12 bulan** — tidak ada pilihan Beli Putus/Cicilan.
2. Klik **"Ajukan Konsultasi"** (produk fisik) atau **"Berlangganan"** (produk layanan).
3. Isi form:
   - **Produk** (dropdown), **Skema Pembelian** (Beli Putus / Cicilan — otomatis
     hilang untuk produk subscription)
   - **Lama Cicilan** (dropdown 3/5/7 tahun = 36/60/84 bulan, muncul bila memilih
     Cicilan). Pilihan ini tersimpan ke Sales Order sebagai skema + tenor dan
     menghasilkan **Payment Schedule** native ERPNext.
   - Checkbox add-on "subscription on-demand" **sudah dihapus** — langganan
     sekarang hanya lewat produk layanan (SVC-FILTER).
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
   - Link tanda tangan customer langsung muncul di dialog (tombol **Salin Link**).
4. Quotation terbentuk (draft). Sales rep bisa **menyesuaikan** rate/catatan bila perlu.
5. Ambil link tanda tangan customer — tiga cara:
   - Form Quotation → grup tombol **i-Life → "Generate Link Tanda Tangan"** (membuat token
     acak baru + dialog berisi **Salin Link** / **Buka di Tab Baru**).
   - Tombol kecil **"Salin Link"** di bawah field **Link Tanda Tangan** pada form.
   - **List Quotation** (menu Selling → Quotation) → kolom **Link Tanda Tangan**: klik link
     untuk membuka, klik ikon 📋 untuk copy. Gunakan "Kolom" bila kolom belum tampil.
6. Bagikan link ke customer via WhatsApp/email. Formatnya **link storefront Next.js**
   (bukan link ERPNext):

   ```
   http://localhost:3000/sign/<token>
   ```

   Base URL diatur sekali di ERPNext (default `http://localhost:3000`):

   ```bash
   bench --site ilife-management.local set-config -g ilife_storefront_url http://localhost:3000
   # atau via docker compose: ILIFE_STOREFRONT_URL di .env
   ```

7. Setelah customer menandatangani: status quotation berubah **Ditandatangani**,
   **Sales Order** otomatis terbentuk (status: To Deliver and Bill), dan tanda tangan
   tersimpan pada field **Signature** di Quotation.

> Tombol "Generate Link Tanda Tangan" selalu membuat token acak baru; link lama otomatis
> tidak berlaku (ada konfirmasi sebelum mengganti).

> **Signature field**: `ilife_signature` bertipe **Signature** (electronic signature native
> ERPNext — <https://docs.frappe.io/erpnext/electronic-signature>). Nilainya data URL PNG
> hasil gambar customer, sehingga tanda tangan tampil langsung di form Quotation.

---

## 3. Customer — menandatangani & membayar (Next.js)

1. Buka link `/sign/<token>` yang diterima. Review perjanjian + jadwal pembayaran.
2. Isi **Nama Penandatangan**, lalu **gambar tanda tangan** di area canvas
   (mouse / jari / stylus — ada tombol **Bersihkan**), lalu klik
   **"Tanda Tangani Perjanjian"**.
   → Tanda tangan tersimpan sebagai **electronic signature** pada Quotation ERPNext,
   status quotation: **Ditandatangani**, Sales Order resmi terbentuk.
   → Halaman menampilkan preview tanda tangan + tombol **"Bayar Sekarang"**.
3. Klik **"Bayar Sekarang"** → popup **Midtrans Snap** terbuka (DP utk Cicilan /
   harga penuh utk Beli Putus).
   - Pembayaran hanya bisa dilakukan **setelah** perjanjian ditandatangani.
   - Bila Snap tidak bisa dimuat, halaman otomatis dialihkan ke halaman pembayaran
     Midtrans (`redirect_url`).
4. Selesaikan pembayaran di Midtrans → halaman menampilkan **Pembayaran diterima**.
   - **Tidak perlu webhook**: setelah bayar, klik **"Cek Status Pembayaran"**
     (tersedia di halaman `/status`, setelah tanda tangan, dan di ERPNext
     Sales Order/Quotation). Sistem menanyakan langsung ke Midtrans Status API
     dan mencatat Payment Entry begitu transaksi `settlement`/`capture`.
5. Setelah pembayaran lunas, **membership Subscription aktif otomatis**
   (lihat bagian 6).
6. Cek status kapan saja di `/status`: timeline, jadwal cicilan, membership.
   Nomor pesanan berformat **CRM-OPP-YYYY-#####** (nomor Opportunity).

> **Mock mode**: jika server key Midtrans belum diisi, tombol Bayar akan
> mensimulasikan settlement — berguna untuk demo tanpa internet.

---

## 4. Admin — penagihan lanjutan, delivery & cek pembayaran (ERPNext Desk)

Setelah customer **Paid** (Payment Entry otomatis terbentuk di Accounting):

1. Buka **Selling → Sales Order** (status: *To Deliver and Bill*, `advance_paid` terisi).
   - Tombol **i-Life → "Cek Status Midtrans"**: menanyakan status transaksi ke
     Midtrans (pengganti webhook). Bila `settlement`/`capture`, Payment Entry
     dibuat otomatis dan status pembayaran berubah.
   - Tombol **i-Life → "Lihat Subscription"** muncul bila SO punya membership.
2. **Pesanan produk**: tombol **i-Life → "Mulai Pengiriman"** membuat draft
   Delivery Note (nomor DN muncul di field **i-Life Delivery Note**). Buka DN
   untuk cek barang, lalu **i-Life → "Selesaikan Pengiriman"** → DN di-submit
   (`per_delivered` = 100%, status SO jadi *To Bill*/*Completed*) → pesanan
   **Done** di sisi customer. Tombol **"Lihat Delivery Note"** tersedia untuk
   membuka dokumennya.
3. **Pesanan subscription/layanan** (tanpa Delivery Note): setelah dibayar, klik
   **i-Life → "Selesaikan Pesanan (Done)"** — status customer langsung **Done**
   (tidak menggantung di Paid) dan membership tetap aktif.
   - **Jadwal cicilan** (order Cicilan) tetap tercatat di Sales Order
     (Payment Schedule), dan tampil di `/status` hanya untuk skema Cicilan.
   - Kolom Sales Order: **Subscription Order** (`is_subscription`), **Skema
     Pembelian**, dan **Tenor (Tahun)** — sales rep langsung tahu ini pembelian
     produk (Beli Putus / Cicilan) atau langganan.
4. Untuk penagihan cicilan bulanan berikutnya: buat **Sales Invoice** dari Sales Order
   per jatuh tempo, atau catat pembayaran manual dengan **Payment Entry** (mode:
   Midtrans/Bank) dan alokasikan ke Sales Order.

---

## 5. Membership / Subscription

- **Aktif otomatis setelah pembayaran lunas** (bukan saat tanda tangan) untuk
  order produk layanan subscription (mis. SVC-FILTER). Add-on subscription pada
  pembelian produk sudah dihapus dari alur.
- Dokumen: **Subscription** native (`/app/subscription`), plan dari
  **Subscription Plan** (`/app/subscription-plan`) = `i-Life Servis Filter On-Demand`
  (SVC-FILTER, 12 bulan, Rp1.500.000).
- Relasi: `Sales Order.ilife_subscription` ⇄ `Subscription.ilife_sales_order`
  (dipakai untuk idempotensi & status customer).
- Periode: mulai tanggal pembayaran, `end_date` = +12 bulan + 1 hari
  (validasi ERPNext mensyaratkan akhir periode setelah satu siklus billing).
- **Customer** melihat membership di:
  - `/status` → kartu **Membership** setelah pembayaran lunas.
  - `/subscription` (menu **Membership**) → masukkan nomor pesanan + email.

---

## 6. Admin — Accounting (menu Accounting)

- **Payment Entry** otomatis (dari Midtrans / tombol cek status) tercatat di **Receivables**.
- **Profit & Loss / Financial Reports** aman dibuka (shim PostgreSQL sudah dipasang).
- **Subscription Management → Subscription Plan** berisi plan
  `i-Life Servis Filter On-Demand` (SVC-FILTER, 12 bulan, Rp1.500.000).

---

## 7. Konfigurasi Midtrans (sekali di awal)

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
1. **Webhook opsional** — aplikasi ini memakai tombol **Cek Status Pembayaran**
   (Midtrans Status API) sehingga tidak wajib webhook. Kalau ingin realtime,
   isi **Settings → Configuration → Payment Notification URL**:
   `https://<domain-publik>/api/method/ilife_orders.ilife.api.payments.midtrans_webhook`
   (localhost tidak bisa menerima webhook → gunakan ngrok/cloudflared).
2. Keys Sandbox/Production sesuai environment.

### Next.js (client-side)
- Nilai dibaca **saat runtime** dari `/api/payment-config` (tidak perlu rebuild image):
  ```
  NEXT_PUBLIC_MIDTRANS_CLIENT_KEY=SB-Mid-client-xxxxxxxx
  NEXT_PUBLIC_MIDTRANS_SNAP_URL=https://app.sandbox.midtrans.com/snap/snap.js
  ```
  (di docker compose: `MIDTRANS_CLIENT_KEY` + `MIDTRANS_SNAP_URL`)
- **Pasangan key harus diambil dari dashboard environment yang sama**:
  - Sandbox → <https://dashboard.sandbox.midtrans.com> → Settings → Access Keys
  - Production → <https://dashboard.midtrans.com> → Settings → Access Keys
  - Catatan: client key sandbox di dashboard baru **tidak selalu** berprefix
    `SB-Mid-client-` (prefix `SB-` hanya format lama), jadi jangan menebak environment
    dari prefix. Kalau popup Snap menampilkan "Invalid Client Key", ambil ulang pasangan
    key dari tab dashboard yang benar.

**Perilaku otomatis**:
- Server key kosong → **mock mode** (tombol Bayar mensimulasikan settlement).
- Server key terisi → Snap token asli dari Midtrans (`POST /snap/v1/transactions`),
  settlement dikonfirmasi via webhook / Status API (`confirm_payment`).
- Error Midtrans ditampilkan apa adanya (mis. `401` = server key salah).

---

## 8. Ringkasan status

```
Opportunity (ajukan konsultasi) → Lead (sales rep menangani)
→ Signed (e-sign) → Payment Pending (bon + Snap)
→ Paid (Payment Entry + Membership Subscription aktif otomatis)
→ Delivery (DN draft) → Done (DN submit, atau tombol Done utk order subscription)
```

---

## 9. Troubleshooting singkat

| Gejala | Penyebab & solusi |
| --- | --- |
| Tombol **Bayar** gagal `417 EXPECTATION FAILED` | Itu HTTP status Frappe untuk pesan validasi. Pesan aslinya sekarang ditampilkan (mis. "Perjanjian belum ditandatangani", "Sign link has expired"). Kalau dulu gagal karena "Sales Order not found": sejak versi ini Sales Order dibuat otomatis saat pembayaran. |
| Popup Snap tidak muncul / kosong | Client key kosong atau tidak cocok dengan environment Snap URL. Ambil pasangan server+client key dari dashboard environment yang sama (prefix `SB-Mid-client-` hanya format lama, bukan patokan). |
| Link tanda tangan menunjuk `ilife-management.local:8006` | Baru dibuat sebelum `ilife_storefront_url` diset. Klik **Generate Link Tanda Tangan** ulang, atau jalankan backfill (`bench --site ... execute ilife_orders.ilife.install.backfill_sign_urls`). |
| Sudah bayar tapi status belum **Lunas** | Klik **"Cek Status Pembayaran"** (di `/status`, halaman tanda tangan, atau tombol i-Life di Sales Order/Quotation). Ini memanggil Midtrans Status API tanpa webhook. |
| Tombol **Selesaikan Pesanan (Done)** tidak muncul | Tombol hanya tampil untuk `Subscription Order = 1`, sudah dibayar (`advance_paid` > 0 atau Payment Status `Lunas`), dan belum Done. JS desk memakai cache-busting `?v=`; kalau baru update app, naikkan `ILIFE_ASSET_VERSION` di `hooks.py` lalu `bench clear-cache` + hard refresh. |
| Status pesanan subscription stuck di **Paid** | Buka Sales Order → **i-Life → Selesaikan Pesanan (Done)**. Order langganan tidak punya Delivery Note, jadi ditutup lewat tombol ini. |
| Membership belum muncul setelah bayar | Subscription dibuat saat Payment Entry tercatat. Pastikan pembayaran sudah `settlement` (jalankan Cek Status), lalu buka `/subscription` atau `/app/subscription`. |
| Produk subscription masih menampilkan Beli Putus/Cicilan | Pastikan `Item.ilife_product_type = Subscription` pada produk tersebut (mis. SVC-FILTER), lalu refresh storefront. |
| Tombol i-Life tidak muncul di desk | Cache hooks lama: `bench --site ilife-management.local clear-cache`, lalu refresh browser (Ctrl/Cmd+Shift+R). |
| Kolom **Link Tanda Tangan** tidak tampil di list | Klik ikon **Kolom** di list Quotation lalu centang "Link Tanda Tangan" (juga sudah `in_list_view`). |

