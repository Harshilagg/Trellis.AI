import type { NextConfig } from 'next';

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  images: { unoptimized: true },
  // case files are at most 10 MB; the API checks the exact limit
  experimental: { serverActions: { bodySizeLimit: '11mb' } },
};

export default nextConfig;
