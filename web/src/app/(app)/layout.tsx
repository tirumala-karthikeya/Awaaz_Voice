import type { Metadata } from 'next'
import { AskWidget } from '@/components/ask-widget'
import { Providers } from '@/lib/providers'

// Signed-in pages are private: keep them out of search engines.
export const metadata: Metadata = { robots: { index: false, follow: false } }

export default function AppLayout({ children }: { children: React.ReactNode }) {
  // Data fetching lives only where it is used; public pages ship without it.
  // The corner Ask panel lives here, not in each page, so a conversation survives moving between pages.
  return (
    <Providers>
      {children}
      <AskWidget />
    </Providers>
  )
}
