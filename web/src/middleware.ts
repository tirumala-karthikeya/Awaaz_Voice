import { type NextRequest, NextResponse } from 'next/server'
import { SESSION_COOKIE } from '@/config/session'

const PRIVATE = ['/dashboard', '/report', '/review', '/reports', '/ask', '/summaries', '/team']
const isDev = process.env.NODE_ENV !== 'production'

/**
 * The live call's signalling server (AWAAZ_LIVEKIT_URL, the same URL the API hands out).
 * LiveKit Cloud moves calls between regional hosts, so a *.livekit.cloud URL allows them all.
 * Audio itself goes over WebRTC, which CSP does not cover.
 */
function liveKit(): string {
  const raw = process.env.AWAAZ_LIVEKIT_URL
  if (!raw)
    return ''
  try {
    const u = new URL(raw)
    const host = u.hostname.endsWith('.livekit.cloud') ? '*.livekit.cloud' : u.host
    return ['wss:', 'https:'].includes(u.protocol) ? ` wss://${host} https://${host}` : ` ws://${host} http://${host}`
  }
  catch {
    return ''
  }
}

/**
 * Content-Security-Policy with a fresh nonce per request. Next reads the nonce
 * from the request's CSP header and puts it on its own <script> tags, so only
 * scripts this server sent can run. Styles stay 'unsafe-inline' because
 * next/font and next/image write inline style attributes.
 */
function csp(nonce: string): string {
  return [
    `default-src 'self'`,
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${isDev ? ` 'unsafe-eval'` : ''}`,
    `style-src 'self' 'unsafe-inline'`,
    `img-src 'self' data: blob:`,
    `font-src 'self'`,
    `connect-src 'self'${liveKit()}${isDev ? ' ws:' : ''}`,
    `media-src 'self' blob:`,
    `frame-ancestors 'none'`,
    `base-uri 'self'`,
    `form-action 'self'`,
    `object-src 'none'`,
  ].join('; ')
}

export function middleware(req: NextRequest) {
  const { pathname } = req.nextUrl

  // Pages behind sign-in. (The API checks the token itself; this only avoids a flash of empty pages.)
  if (PRIVATE.some(p => pathname === p || pathname.startsWith(`${p}/`)) && !req.cookies.get(SESSION_COOKIE)) {
    const url = req.nextUrl.clone()
    url.pathname = '/login'
    url.search = ''
    return NextResponse.redirect(url)
  }

  const nonce = btoa(crypto.randomUUID())
  const policy = csp(nonce)
  const headers = new Headers(req.headers)
  headers.set('x-nonce', nonce)
  headers.set('content-security-policy', policy)

  const res = NextResponse.next({ request: { headers } })
  res.headers.set('content-security-policy', policy)
  return res
}

export const config = {
  // Every page; not API routes, build assets, images or metadata files.
  matcher: [{
    source: '/((?!api|_next/static|_next/image|favicon.ico|icon.svg|robots.txt|sitemap.xml|opengraph-image).*)',
    missing: [{ type: 'header', key: 'next-router-prefetch' }, { type: 'header', key: 'purpose', value: 'prefetch' }],
  }],
}
