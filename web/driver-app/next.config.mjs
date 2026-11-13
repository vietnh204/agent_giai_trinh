/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Thẩm định AI (OCR + VLM) có thể mất hơn 30s, mặc định proxy cắt kết nối -> "socket hang up" / 500.
  experimental: { proxyTimeout: 180000 },
  images: {
    unoptimized: true,
    remotePatterns: [
      {
        protocol: 'https',
        hostname: 'lh3.googleusercontent.com',
      },
    ],
  },
  async rewrites() {
    return [
      {
        source: '/api/:path*',
        destination: 'http://127.0.0.1:8001/api/:path*',
      },
      {
        source: '/cases/:path*',
        destination: 'http://127.0.0.1:8001/cases/:path*',
      },
      {
        source: '/analyses/:path*',
        destination: 'http://127.0.0.1:8001/analyses/:path*',
      },
      {
        source: '/chatbot/:path*',
        destination: 'http://127.0.0.1:8001/chatbot/:path*',
      },
    ];
  },
};

export default nextConfig;
