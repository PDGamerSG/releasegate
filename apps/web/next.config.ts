import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The container image (apps/web/Dockerfile) sets NEXT_OUTPUT=standalone to ship a
  // self-contained server. Render and local builds leave it unset and run `next start`.
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
  cacheComponents: true,
  // The dev badge sits over the sidebar footer in screen recordings of the app.
  devIndicators: false,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
