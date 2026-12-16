import type { Metadata } from 'next'

export const metadata: Metadata = { title: 'Ask about your programmes' }

export default function Layout({ children }: { children: React.ReactNode }) {
  return children
}
