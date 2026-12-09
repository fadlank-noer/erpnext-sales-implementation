import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import Link from "next/link";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "i-Life | Water Purifier Store",
  description:
    "i-Life Water Purifier — beli putus atau cicilan 3/5/7 tahun dengan paket servis filter dan garansi penuh.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="id" className={`${geistSans.variable} ${geistMono.variable}`}>
      <body>
        <header className="header">
          <div className="header-inner">
            <Link href="/">
              <img src="/custom-logo.png" alt="i-Life" className="logo" />
            </Link>
            <nav className="nav">
              <Link href="/">Produk</Link>
              <Link href="/status">Cek Status Pesanan</Link>
              <Link href="/subscription">Membership</Link>
            </nav>
          </div>
        </header>
        {children}
        <footer className="footer">
          <div className="footer-inner">
            <span>
              © {new Date().getFullYear()} i-Life — Clean water, healthy life.
            </span>
            <span>Powered by ERPNext + Next.js</span>
          </div>
        </footer>
      </body>
    </html>
  );
}
