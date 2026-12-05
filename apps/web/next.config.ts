import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The container image (apps/web/Dockerfile) sets NEXT_OUTPUT=standalone to ship a
  // self-contained server. Render and local builds leave it unset and run `next start`.
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
  cacheComponents: true,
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
