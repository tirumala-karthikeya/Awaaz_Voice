import type { NextRequest } from 'next/server'
import { startSession } from '../../../_lib/session'

/** Log in as a demo user (only when the API has DEMO_LOGIN on). */
export async function POST(req: NextRequest) {
  return startSession(req, '/api/v1/auth/demo-login')
}

export const dynamic = 'force-dynamic'
