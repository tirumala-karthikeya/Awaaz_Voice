import 'server-only'
import { type NextRequest, NextResponse } from 'next/server'
import { API_BASE_URL } from '@/config/bff'
import { SESSION_COOKIE, SESSION_MAX_AGE_SECONDS } from '@/config/session'
import { guard } from './guard'

/**
 * Sign in through the API (demo pick, phone + PIN, or accepting an invite) and keep the
 * token in an httpOnly cookie that lasts as long as the token does. The browser only
 * ever gets the user back, never the token.
 */
export async function startSession(req: NextRequest, apiPath: string): Promise<NextResponse> {
  const blocked = guard(req, 'login')
  if (blocked)
    return blocked
  let upstream: Response
  try {
    upstream = await fetch(`${API_BASE_URL}${apiPath}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: await req.text(),
      cache: 'no-store',
    })
  }
  catch {
    return NextResponse.json({ detail: 'The Awaaz API is not reachable. Is it running?' }, { status: 502 })
  }
  const body = await upstream.json().catch(() => ({}))
  if (!upstream.ok)
    return NextResponse.json(body, { status: upstream.status })

  const res = NextResponse.json({ user: body.user })
  res.cookies.set(SESSION_COOKIE, body.token, {
    httpOnly: true,
    sameSite: 'lax',
    secure: process.env.NODE_ENV === 'production' && process.env.AWAAZ_INSECURE_COOKIE !== 'true',
    path: '/',
    maxAge: Number(body.expires_in) || SESSION_MAX_AGE_SECONDS,
  })
  return res
}
