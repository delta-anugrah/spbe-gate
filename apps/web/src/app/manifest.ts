import type { MetadataRoute } from "next";
import { getTranslations } from "next-intl/server";

// Lets the tablet install the gate as an app: full screen, its own icon (public in access.ts, asked before sign-in).
export default async function manifest(): Promise<MetadataRoute.Manifest> {
  const t = await getTranslations("meta");
  return {
    id: "/",
    name: t("title"),
    short_name: t("shortName"),
    description: t("description"),
    start_url: "/mulai",
    scope: "/",
    display: "standalone",
    orientation: "portrait", // the gate tablet (Galaxy Tab A11) stands upright
    background_color: "#eef2f7", // the page's --bg, so Chrome's own launch screen blends into the splash
    theme_color: "#eef2f7",
    icons: [
      { src: "/icon.svg", sizes: "any", type: "image/svg+xml" },
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/icons/maskable-192.png", sizes: "192x192", type: "image/png", purpose: "maskable" },
      { src: "/icons/maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
