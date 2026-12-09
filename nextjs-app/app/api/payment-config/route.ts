import { NextResponse } from "next/server";

/**
 * Konfigurasi Midtrans untuk browser, dibaca saat RUNTIME (bukan di-inline saat
 * build seperti NEXT_PUBLIC_*). Dengan begitu nilai di docker-compose/.env
 * langsung berlaku tanpa rebuild image.
 */
export const dynamic = "force-dynamic";

export async function GET() {
  return NextResponse.json({
    clientKey:
      process.env.NEXT_PUBLIC_MIDTRANS_CLIENT_KEY ??
      process.env.MIDTRANS_CLIENT_KEY ??
      "",
    snapUrl:
      process.env.NEXT_PUBLIC_MIDTRANS_SNAP_URL ??
      "https://app.sandbox.midtrans.com/snap/snap.js",
  });
}
