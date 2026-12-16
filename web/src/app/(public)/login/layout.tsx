import type { Metadata } from 'next'
import { Providers } from '@/lib/providers'

export const metadata: Metadata = {
  title: 'Sign in',
  description: 'Sign in to Awaaz with your phone number and PIN.',
  robots: { index: false, follow: true },
}

export default function LoginLayout({ children }: { children: React.ReactNode }) {
  // Data fetching lives only where it is used; public pages ship without it.
  return <Providers>{children}</Providers>
}
