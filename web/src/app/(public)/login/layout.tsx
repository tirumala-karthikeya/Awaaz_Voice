import type { Metadata } from 'next'
import { Providers } from '@/lib/providers'

export const metadata: Metadata = {
  title: 'Sign in to the demo',
  description: 'Choose a demo user to see Awaaz the way a teacher, CRP, BRP or programme lead would.',
  robots: { index: false, follow: true },
}

export default function LoginLayout({ children }: { children: React.ReactNode }) {
  // Data fetching lives only where it is used; public pages ship without it.
  return <Providers>{children}</Providers>
}
