import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* cacheComponents dimatikan supaya server component bisa force-dynamic
     (data produk selalu fresh dari ERPNext). partialPrefetching bergantung
     pada cacheComponents, jadi juga dimatikan. */
};

export default nextConfig;
