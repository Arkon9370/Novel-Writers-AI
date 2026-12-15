import type { NextConfig } from "next";

const nextConfig: NextConfig = process.env.NOVEL_STATIC_EXPORT === "1" ? { output: "export" } : {
  async rewrites() {
    const backend = process.env.API_INTERNAL_URL ?? "http://127.0.0.1:8000";
    return [{ source: "/api/:path*", destination: `${backend}/:path*` }];
  },
};

export default nextConfig;
