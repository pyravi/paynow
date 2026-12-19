/** @type {import('next').NextConfig} */
// BACKEND_URL is read at build time (it is baked into the rewrite rule).
const backend = process.env.BACKEND_URL ?? "http://localhost:8000";

const nextConfig = {
  output: "standalone",
  poweredByHeader: false,
  // Same-origin proxy: the browser only talks to the web app, so the httpOnly
  // session cookie is first-party and no CORS is needed.
  async rewrites() {
    return {
      beforeFiles: [{ source: "/", destination: "/index.html" }],
      afterFiles: [{ source: "/api/v1/:path*", destination: `${backend}/api/v1/:path*` }],
    };
  },
};

export default nextConfig;
