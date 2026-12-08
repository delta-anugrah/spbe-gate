import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const withNextIntl = createNextIntlPlugin("./src/i18n/request.ts");

const nextConfig: NextConfig = {
  poweredByHeader: false,
  reactStrictMode: true,
  // Maps let the frontend reporter resolve browser stack traces.
  productionBrowserSourceMaps: true,
  // The edge's Postgres driver runs on the server only; Next must not bundle it.
  serverExternalPackages: ["pg"],
  // dev only: Next blocks its dev scripts on another host name, so 127.0.0.1 never hydrated (Abel 2026-12-08)
  allowedDevOrigins: ["127.0.0.1"],
  experimental: {
    // dev only: a stale cache from an earlier run told every browser tab to reload, over and over (Abel 2026-12-08)
    turbopackFileSystemCacheForDev: false,
  },
};

export default withNextIntl(nextConfig);
