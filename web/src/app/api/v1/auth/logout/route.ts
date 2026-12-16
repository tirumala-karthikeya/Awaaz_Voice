import { type NextRequest, NextResponse } from 'next/server'
import { SESSION_COOKIE } from '@/config/session'
import { guard } from '../../../_lib/guard'

export async function POST(req: NextRequest) {
  const blocked = guard(req, 'logout')
  if (blocked)
    return blocked
  const res = NextResponse.json({ ok: true })
  res.cookies.delete(SESSION_COOKIE)
  return res
}

export const dynamic = 'force-dynamic'
