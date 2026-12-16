import type { Metadata, Viewport } from 'next'
import { Anek_Devanagari, Anek_Kannada, Anek_Latin, Anek_Telugu } from 'next/font/google'
import { headers } from 'next/headers'
import { SITE_URL } from '@/config/site'
import './globals.css'

// Anek (Ek Type) draws Latin, Devanagari, Kannada and Telugu as one family, so a
// Hindi, Kannada or Telugu report looks like the same product. Self-hosted by Next;
// the Indic files download only when those characters appear (unicode-range).
const latin = Anek_Latin({ subsets: ['latin'], axes: ['wdth'], variable: '--font-latin', display: 'swap' })
// Indic faces skip the width axis (only Latin headings use condensed widths); that keeps the downloads small for field phones.
const kannada = Anek_Kannada({ subsets: ['kannada'], variable: '--font-kannada', display: 'swap', preload: false })
const devanagari = Anek_Devanagari({ subsets: ['devanagari'], variable: '--font-devanagari', display: 'swap', preload: false })
const telugu = Anek_Telugu({ subsets: ['telugu'], variable: '--font-telugu', display: 'swap', preload: false })

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: { default: 'Awaaz: speak a school report', template: '%s | Awaaz' },
  description: 'Field staff report school visits by voice, call, form or photo in Hindi, Kannada, Telugu or English. Each Mantra4Change programme sees its own dashboard.',
  applicationName: 'Awaaz',
  openGraph: { type: 'website', siteName: 'Awaaz', locale: 'en_IN' },
}

export const viewport: Viewport = { width: 'device-width', initialScale: 1, themeColor: '#ffffff' }

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  // Reading the request makes every page render per request, so the CSP nonce
  // from middleware.ts reaches Next's own scripts.
  await headers()
  return (
    <html lang="en" className={`${latin.variable} ${kannada.variable} ${devanagari.variable} ${telugu.variable}`}>
      <body>
        <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded focus:bg-surface focus:px-4 focus:py-2 focus:text-ink">
          Skip to content
        </a>
        {children}
      </body>
    </html>
  )
}
