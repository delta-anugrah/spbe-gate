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
  // /api/v1/x is served by /api/x. Never a rewrite in src/proxy.ts: Next sees 127.0.0.1 and localhost there as two
  // servers and calls itself, over TLS behind the PC's HTTPS (500 on every tablet call, 2026-12-26).
  rewrites: () =>
    Promise.resolve({
      beforeFiles: [{ source: "/api/v1/:path*", destination: "/api/:path*" }],
      afterFiles: [],
      fallback: [],
    }),
  // pages merged into tabbed ones (2026-12-16): old links and bookmarks open their tab; run before the proxy
  redirects: () =>
    Promise.resolve(
      (
        [
          ["/daftar", "/?tab=daftar"],
          ["/tag-rfid", "/kendaraan?tab=tag"],
          ["/daftar-rfid", "/kendaraan?tab=pasang"],
          ["/developer/gate-keluar-saja", "/developer/uji-gate?tab=keluar"],
          ["/developer/peran", "/developer/peran-akses?tab=peran"],
          ["/developer/hak-akses", "/developer/peran-akses?tab=hak-akses"],
          ["/developer/reader-rfid", "/developer/perangkat?tab=rfid"],
          ["/developer/kamera-anpr", "/developer/perangkat?tab=anpr"],
        ] as const
      ).map(([source, destination]) => ({ source, destination, permanent: false })),
    ),
  experimental: {
    // the rewrite matches /api/v1 as authorize judges it: /API/v1/x must not reach an API judged as a page
    caseSensitiveRoutes: true,
    // dev only: a stale cache from an earlier run told every browser tab to reload, over and over (Abel 2026-12-08)
    turbopackFileSystemCacheForDev: false,
  },
};

export default withNextIntl(nextConfig);
