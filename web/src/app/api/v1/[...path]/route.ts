import type { NextRequest } from 'next/server'
import { proxyToApi } from '../../_lib/proxy'

type Ctx = { params: Promise<{ path: string[] }> }

async function handler(req: NextRequest, { params }: Ctx) {
  const { path } = await params
  return proxyToApi(req, `/api/v1/${path.map(encodeURIComponent).join('/')}`)
}

export const dynamic = 'force-dynamic'
export { handler as DELETE, handler as GET, handler as PATCH, handler as POST, handler as PUT }
