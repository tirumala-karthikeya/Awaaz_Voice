import type { NextRequest } from 'next/server'
import { startSession } from '../../../_lib/session'

/** Sign in with phone number + PIN. */
export async function POST(req: NextRequest) {
  return startSession(req, '/api/v1/auth/login')
}

export const dynamic = 'force-dynamic'
