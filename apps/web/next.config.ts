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
  // /api/v1/x is /api/x; not in src/proxy.ts (500 behind HTTPS), nor beforeFiles, which ignores caseSensitiveRoutes
  rewrites: () =>
    Promise.resolve({
      beforeFiles: [],
      afterFiles: [{ source: "/api/v1/:path*", destination: "/api/:path*" }],
      fallback: [],
    }),
  // 51 voice clips are asked for each time the gate opens: kept a year, their address carries the app's version (clip-url.ts)
  headers: () =>
    Promise.resolve([
      {
        source: "/suara/:clip*",
        has: [{ type: "query", key: "v" }],
        headers: [{ key: "Cache-Control", value: "public, max-age=31536000, immutable" }],
      },
    ]),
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
    // /API/v1/x must not match the rewrite: with a prefetch header it skips the sign-in check
    caseSensitiveRoutes: true,
    // dev only: a stale cache from an earlier run told every browser tab to reload, over and over (Abel 2026-12-08)
    turbopackFileSystemCacheForDev: false,
  },
};

export default withNextIntl(nextConfig);
