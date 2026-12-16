import type { NextConfig } from 'next'

const nextConfig: NextConfig = {
  output: 'standalone',
  poweredByHeader: false,
  // Put <title> and meta tags in <head> for every client, not only known bots (search tools and link previews read the head).
  htmlLimitedBots: /.*/,
  async headers() {
    return [{
      source: '/:path*',
      headers: [
        { key: 'X-Content-Type-Options', value: 'nosniff' },
        { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
        // microphone is needed for voice notes and the AI call (Phase 2); HTTPS required outside localhost
        { key: 'Permissions-Policy', value: 'microphone=(self), camera=(self), geolocation=()' },
        { key: 'X-Frame-Options', value: 'DENY' },
        { key: 'Cross-Origin-Opener-Policy', value: 'same-origin' },
        // HSTS only when served over HTTPS (set AWAAZ_HTTPS=true behind TLS).
        ...(process.env.AWAAZ_HTTPS === 'true' ? [{ key: 'Strict-Transport-Security', value: 'max-age=63072000; includeSubDomains' }] : []),
      ],
    }]
  },
}

export default nextConfig
