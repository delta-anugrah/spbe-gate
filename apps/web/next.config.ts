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
};

export default withNextIntl(nextConfig);
