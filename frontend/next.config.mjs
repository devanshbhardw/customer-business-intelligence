/** Proxies /api/* to the FastAPI backend, so the browser only talks to one origin. */
const API_URL = process.env.API_URL || "http://127.0.0.1:8000";

/** @type {import('next').NextConfig} */
const nextConfig = {
  // Ask AI calls can take a while (Gemini + several SQL queries): allow up to 3 minutes through the proxy
  experimental: { proxyTimeout: 180_000 },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
  },
};
export default nextConfig;
