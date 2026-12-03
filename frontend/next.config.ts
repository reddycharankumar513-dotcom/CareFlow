import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  output: "standalone",
  outputFileTracingRoot: process.cwd(),
  distDir: process.env.VERCEL_ENV === "development" ? ".next-services" : process.env.CAREFLOW_ISOLATED_BUILD === "1" ? ".next-verify" : ".next",
};

export default nextConfig;
