import type { NextConfig } from 'next';

/** Static export: the marketing site is plain HTML, CSS and JS with no server. */
const nextConfig: NextConfig = {
  output: 'export',
  reactStrictMode: true,
  poweredByHeader: false,
  images: { unoptimized: true },
};

export default nextConfig;
