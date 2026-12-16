import 'server-only'
import { type NextRequest, NextResponse } from 'next/server'

/**
 * Two checks every BFF route runs before talking to the API.
 *
 * 1. Same origin for anything that changes data. The session cookie is
 *    SameSite=Lax already; this closes the remaining cross-site POST paths.
 * 2. A per-IP request budget, so one client cannot burn the AI credits or
 *    hammer the API. In-memory: fine for one web container. With several
 *    replicas, move the counters to Redis or rate-limit at the load balancer.
 *
 * The client IP comes from X-Forwarded-For, which is only trustworthy behind
 * a proxy that overwrites it (set that up in deployment; see docs/deployment.md).
 */

const UNSAFE = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])

function sameOrigin(req: NextRequest): boolean {
  if (!UNSAFE.has(req.method))
    return true
  const origin = req.headers.get('origin')
  if (!origin)
    return req.headers.get('sec-fetch-site') === 'same-origin'
  const host = req.headers.get('x-forwarded-host') ?? req.headers.get('host')
  try {
    return new URL(origin).host === host
  }
  catch {
    return false
  }
}

type Bucket = { hits: number[] }
const buckets = new Map<string, Bucket>()

function allow(key: string, limit: number, windowMs: number): { ok: true } | { ok: false, retryAfter: number } {
  const now = Date.now()
  const b = buckets.get(key) ?? { hits: [] }
  b.hits = b.hits.filter(t => now - t < windowMs)
  if (b.hits.length >= limit) {
    buckets.set(key, b)
    return { ok: false, retryAfter: Math.ceil((windowMs - (now - b.hits[0])) / 1000) }
  }
  b.hits.push(now)
  buckets.set(key, b)
  // Keep memory bounded: drop idle clients now and then.
  if (buckets.size > 5000) {
    for (const [k, v] of buckets) {
      if (!v.hits.some(t => now - t < windowMs))
        buckets.delete(k)
    }
  }
  return { ok: true }
}

function clientIp(req: NextRequest): string {
  return req.headers.get('x-forwarded-for')?.split(',')[0]?.trim() || req.headers.get('x-real-ip') || 'local'
}

const perMinute = (env: string | undefined, fallback: number) => ({ limit: Number(env) || fallback, windowMs: 60_000 })

/** Requests per IP per minute. Raise them only for automated test runs. */
export const LIMITS = {
  login: perMinute(process.env.AWAAZ_LOGIN_PER_MINUTE, 10),
  logout: perMinute(process.env.AWAAZ_LOGIN_PER_MINUTE, 30),
  api: perMinute(process.env.AWAAZ_API_PER_MINUTE, 240),
}

/** Returns a response to send instead, or null when the request may go ahead. */
export function guard(req: NextRequest, bucket: keyof typeof LIMITS): NextResponse | null {
  if (!sameOrigin(req))
    return NextResponse.json({ detail: 'This request must come from the Awaaz site.' }, { status: 403 })
  const { limit, windowMs } = LIMITS[bucket]
  const r = allow(`${bucket}:${clientIp(req)}`, limit, windowMs)
  if (!r.ok) {
    return NextResponse.json(
      { detail: `Too many requests. Try again in ${r.retryAfter} seconds.` },
      { status: 429, headers: { 'Retry-After': String(r.retryAfter) } },
    )
  }
  return null
}

/** Test hook. */
export function resetGuard() {
  buckets.clear()
}
