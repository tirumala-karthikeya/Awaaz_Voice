import 'server-only'
import { API_BASE_URL } from '@/config/bff'
import type { Features } from './types'

const OFF: Features = {
  form: true,
  photo: false,
  voice: { en: false, hi: false, kn: false, te: false },
  call: { en: false, hi: false, kn: false, te: false },
  call_speaks: { en: false, hi: false, kn: false, te: false },
  call_live: { en: false, hi: false, kn: false, te: false },
  ask_ai: false,
  ask_call: { en: false, hi: false, kn: false, te: false },
  summary_ai: false,
}

/** Which ways of reporting this server can run, for public pages. Falls back to "form only". */
export async function serverFeatures(): Promise<Features> {
  try {
    const res = await fetch(`${API_BASE_URL}/api/v1/system/features`, { next: { revalidate: 60 } })
    return res.ok ? (await res.json() as Features) : OFF
  }
  catch {
    return OFF
  }
}
