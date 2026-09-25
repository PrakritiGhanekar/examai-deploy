import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Produces a small, self-contained server image while remaining fully
  // compatible with Vercel's normal Next.js build.
  output: "standalone",
};

export default nextConfig;
