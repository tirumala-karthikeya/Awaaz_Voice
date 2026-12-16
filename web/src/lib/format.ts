import type { LatestRow, TemplateField } from './types'

export const ROLE_LABEL: Record<string, string> = {
  teacher: 'Teacher',
  head_teacher: 'Head teacher',
  crp: 'CRP',
  brp: 'BRP',
  programme_lead: 'Programme lead',
  leadership: 'Leadership',
  admin: 'Admin',
}

export const CHANNEL_LABEL: Record<LatestRow['channel'], string> = {
  voice: 'Voice note',
  call: 'AI call',
  form: 'Form',
  photo: 'Photo',
}

export const LANG_LABEL: Record<string, string> = { en: 'English', hi: 'हिन्दी', kn: 'ಕನ್ನಡ', te: 'తెలుగు' }

/** Roles that check AI-filled reports from their area (same list as the API's review.REVIEWER_ROLES). */
export const REVIEWER_ROLES = ['crp', 'brp', 'programme_lead', 'leadership', 'admin']

export const STATUS_LABEL: Record<string, string> = {
  submitted: 'Saved',
  needs_review: 'Waiting for review',
  approved: 'Checked',
  rejected: 'Sent back',
  draft: 'Draft',
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** 2026-12-08 -> "8 Dec 2026" (Indian day-month order, no locale surprises). */
export function shortDate(iso: string, withYear = false): string {
  const [y, m, d] = iso.split('-').map(Number)
  if (!y || !m || !d)
    return iso
  return `${d} ${MONTHS[m - 1]}${withYear ? ` ${y}` : ''}`
}

const article = (word: string) => (/^[aeiou]/i.test(word) ? 'an' : 'a')

/** "Voice note from a teacher in Block F" - a sentence instead of a dotted meta string. */
export function reportByline(r: Pick<LatestRow, 'channel' | 'role' | 'block'>): string {
  const role = (ROLE_LABEL[r.role] ?? r.role)
  const who = /^[A-Z]{2,}$/.test(role) ? role : role.toLowerCase()
  return `${CHANNEL_LABEL[r.channel]} from ${article(who)} ${who}${r.block ? ` in ${r.block}` : ''}`
}

/** Answer values as people read them: true -> Yes, lists joined, snake_case spaced out. */
export function humanize(v: unknown): string {
  if (v === true)
    return 'Yes'
  if (v === false)
    return 'No'
  if (Array.isArray(v))
    return v.map(humanize).join(', ')
  const s = String(v).replace(/_/g, ' ')
  return s.charAt(0).toUpperCase() + s.slice(1)
}

/** One answer as a person reads it: dates as "8 Dec 2026", choices in the form's own words. */
export function fieldAnswer(f: Pick<TemplateField, 'type' | 'option_texts'>, v: unknown): string {
  if (v === undefined || v === null || v === '')
    return '—'
  if (f.type === 'date' && typeof v === 'string')
    return shortDate(v, true)
  const one = (x: unknown) => f.option_texts?.[String(x)] ?? humanize(x)
  return Array.isArray(v) ? v.map(one).join(', ') : one(v)
}

/** Group dates the way a reviewer thinks of them: Today, Yesterday, then "6 Dec". */
export function dayHeading(iso: string, today = new Date()): string {
  const local = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  const yesterday = new Date(today)
  yesterday.setDate(today.getDate() - 1)
  if (iso === local(today))
    return 'Today'
  if (iso === local(yesterday))
    return 'Yesterday'
  return shortDate(iso, iso.slice(0, 4) !== String(today.getFullYear()))
}
