import type { NextRequest } from 'next/server'
import { startSession } from '../../../../../_lib/session'

type Ctx = { params: Promise<{ token: string }> }

/** Set a PIN from an invite or reset link, and sign in. */
export async function POST(req: NextRequest, { params }: Ctx) {
  const { token } = await params
  return startSession(req, `/api/v1/auth/invite/${encodeURIComponent(token)}/accept`)
}

export const dynamic = 'force-dynamic'
