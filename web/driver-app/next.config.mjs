/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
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
