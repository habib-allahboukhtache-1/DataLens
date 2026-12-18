// Backend URL used by the server-side API proxy. When unset, the frontend
// talks to NEXT_PUBLIC_API_BASE_URL directly (development default).
const backendInternalUrl = process.env.BACKEND_INTERNAL_URL;

/** @type {import('next').NextConfig} */
const nextConfig = {
  // This monorepo has its own lockfile; pin tracing to it so Next does not
  // infer a parent directory that happens to contain another lockfile.
  outputFileTracingRoot: process.cwd(),
  async rewrites() {
    if (!backendInternalUrl) return [];
    // Same-origin proxy: keeps session cookies first-party and avoids CORS.
    return [
      {
        source: "/api/:path*",
        destination: `${backendInternalUrl}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
