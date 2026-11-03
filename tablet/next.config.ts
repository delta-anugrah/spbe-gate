import type { NextConfig } from "next";

// Static export, served by the edge at / (works with the internet down); API calls go to /api.
const config: NextConfig = { output: "export", trailingSlash: true, images: { unoptimized: true } };

export default config;
