import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // This monorepo has its own lockfile; pin tracing to it so Next does not
  // infer a parent directory that happens to contain another lockfile.
  outputFileTracingRoot: __dirname,
};

export default nextConfig;
