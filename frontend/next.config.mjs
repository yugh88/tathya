// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
/** @type {import('next').NextConfig} */
const api = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"; // "" = same origin
const csp = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline'" + (process.env.NODE_ENV === "development" ? " 'unsafe-eval'" : ""),
  "style-src 'self' 'unsafe-inline'",
  `img-src 'self' data: blob: ${api}`,
  `connect-src 'self' ${api}`,
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "form-action 'self'",
].join("; ");
export default {
  reactStrictMode: true,
  // `make aws-bundle`: a self-contained server for the EC2 deployment (Vercel ignores this)
  ...(process.env.TATHYA_STANDALONE ? { output: "standalone", outputFileTracingRoot: import.meta.dirname } : {}),
  devIndicators: false,
  poweredByHeader: false,
  async redirects() { // the old five-stage screens: their content now lives in a run workspace
    return [{ source: "/deal/:path*", destination: "/", permanent: false },
            { source: "/run/:run/calculations", destination: "/run/:run/analysis", permanent: false }];
  },
  async headers() {
    return [{ source: "/(.*)", headers: [
      { key: "Content-Security-Policy", value: csp },
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "Referrer-Policy", value: "no-referrer" },
      { key: "X-Frame-Options", value: "DENY" },
      { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
    ] }];
  },
};
