import type { Metadata } from 'next'
import { Providers } from '@/lib/providers'

export const metadata: Metadata = {
  title: 'Set your PIN',
  description: 'Accept your Awaaz invite and set the PIN you will sign in with.',
  // An invite link is personal: keep it out of search engines and out of the Referer header.
  robots: { index: false, follow: false },
  referrer: 'no-referrer',
}

export default function JoinLayout({ children }: { children: React.ReactNode }) {
  return <Providers>{children}</Providers>
}
