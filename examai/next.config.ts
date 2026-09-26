import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Render's Docker image needs a self-contained server bundle. Vercel sets
  // VERCEL=1 and should use its normal Next.js runtime packaging instead.
  ...(process.env.VERCEL ? {} : { output: "standalone" as const }),
};

export default nextConfig;
