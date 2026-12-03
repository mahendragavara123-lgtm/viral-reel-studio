import type { NextConfig } from "next";

// The browser talks to /api on the same origin; Next proxies it to the FastAPI backend.
// This keeps the session cookie first-party (httpOnly, SameSite=Lax) and avoids CORS entirely.
const BACKEND = process.env.BACKEND_URL || "http://localhost:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${BACKEND}/api/:path*` }];
  },
  // rewrites buffer the request body; raise the 10 MB default so 1 GB uploads reach the backend intact
  experimental: { middlewareClientMaxBodySize: "1100mb" },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "X-Frame-Options", value: "DENY" },
        ],
      },
    ];
  },
};

export default nextConfig;
