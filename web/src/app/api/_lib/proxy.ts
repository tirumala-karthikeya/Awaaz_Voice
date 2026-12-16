import { type NextRequest, NextResponse } from 'next/server'
import { API_BASE_URL } from '@/config/bff'
import { SESSION_COOKIE } from '@/config/session'
import { guard } from './guard'

/**
 * proxyToApi - the single proxy seam for BFF route handlers (same idea as
 * Xpectrum's proxyTo). The session token lives in an httpOnly cookie; it is
 * turned into `Authorization: Bearer` here, so it never reaches browser JS.
 *
 * Handles:
 *   1. JSON / text bodies     - read as text and forwarded as-is
 *   2. multipart/form-data    - streamed (voice notes, photos)
 *   3. any response body      - streamed back (JSON, audio, SSE)
 */

// "null body status" responses must not carry a body, or Response() throws.
const NULL_BODY_STATUSES: ReadonlySet<number> = new Set([204, 205, 304])

export async function proxyToApi(req: NextRequest, apiPath: string): Promise<NextResponse> {
  const blocked = guard(req, 'api')
  if (blocked)
    return blocked
  const isBodyless = req.method === 'GET' || req.method === 'HEAD'
  const contentType = req.headers.get('content-type') ?? ''

  // Allowlist: only these headers go upstream.
  const headers: Record<string, string> = { Accept: req.headers.get('accept') ?? 'application/json' }
  const token = req.cookies.get(SESSION_COOKIE)?.value
  if (token)
    headers.Authorization = `Bearer ${token}`
  if (!isBodyless && contentType)
    headers['Content-Type'] = contentType
  // Audio players ask for byte ranges (to know the length and to skip around).
  const range = req.headers.get('range')
  if (range && isBodyless)
    headers.Range = range

  const init: RequestInit & { duplex?: 'half' } = { method: req.method, headers, cache: 'no-store' }
  if (!isBodyless) {
    if (contentType.startsWith('multipart/form-data')) {
      init.body = req.body
      init.duplex = 'half'
    }
    else {
      init.body = await req.text()
    }
  }

  let upstream: Response
  try {
    upstream = await fetch(`${API_BASE_URL}${apiPath}${req.nextUrl.search}`, init)
  }
  catch {
    return NextResponse.json({ detail: 'The Awaaz API is not reachable. Is it running?' }, { status: 502 })
  }

  const out = NULL_BODY_STATUSES.has(upstream.status)
    ? new NextResponse(null, { status: upstream.status })
    : new NextResponse(upstream.body, { status: upstream.status })
  const upstreamType = upstream.headers.get('content-type')
  if (upstreamType)
    out.headers.set('content-type', upstreamType)
  for (const h of ['content-length', 'content-range', 'accept-ranges', 'content-disposition']) {
    const v = upstream.headers.get(h)
    if (v)
      out.headers.set(h, v)
  }
  out.headers.set('cache-control', 'no-store')
  if (upstream.status === 401 && token)
    out.cookies.delete(SESSION_COOKIE)
  return out
}
