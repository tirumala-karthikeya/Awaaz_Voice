export type PeriodKey = '30d' | '90d' | 'month'

export const PERIODS: { key: PeriodKey, label: string }[] = [
  { key: '90d', label: 'Last 90 days' },
  { key: '30d', label: 'Last 30 days' },
  { key: 'month', label: 'This month' },
]

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

export function periodRange(key: PeriodKey, today = new Date()): { from: string, to: string } {
  const to = iso(today)
  if (key === 'month')
    return { from: iso(new Date(today.getFullYear(), today.getMonth(), 1)), to }
  const days = key === '30d' ? 29 : 89
  const from = new Date(today)
  from.setDate(from.getDate() - days)
  return { from: iso(from), to }
}
