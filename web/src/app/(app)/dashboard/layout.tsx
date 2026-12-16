import type { Metadata } from 'next'

export const metadata: Metadata = { title: { default: 'Dashboards', template: '%s | Awaaz' } }

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return children
}
