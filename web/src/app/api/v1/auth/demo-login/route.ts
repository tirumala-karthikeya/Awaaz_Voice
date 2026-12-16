import { type NextRequest, NextResponse } from 'next/server'
import { API_BASE_URL } from '@/config/bff'
import { SESSION_COOKIE, SESSION_MAX_AGE_SECONDS } from '@/config/session'
import { guard } from '../../../_lib/guard'

/** Log in as a demo user. The token goes into an httpOnly cookie; the browser only gets the user. */
export async function POST(req: NextRequest) {
  const blocked = guard(req, 'login')
  if (blocked)
    return blocked
  let upstream: Response
  try {
    upstream = await fetch(`${API_BASE_URL}/api/v1/auth/demo-login`, {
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
    maxAge: SESSION_MAX_AGE_SECONDS,
  })
  return res
}

export const dynamic = 'force-dynamic'
