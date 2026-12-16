import { ImageResponse } from 'next/og'

export const alt = 'Awaaz: report a school visit by speaking, in Hindi, Kannada, Telugu or English.'
export const size = { width: 1200, height: 630 }
export const contentType = 'image/png'

const BARS = [3, 9, 14, 7, 2]

/** Share card in the ShikshaGraha light colours. Uses the default font so it builds offline. */
export default function OpenGraphImage() {
  return new ImageResponse(
    (
      <div style={{ width: '100%', height: '100%', display: 'flex', flexDirection: 'column', justifyContent: 'space-between', background: '#f3eef9', color: '#382280', padding: 72 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 18 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            {BARS.map((h, i) => <div key={i} style={{ width: 9, height: h * 5 + 10, borderRadius: 5, background: '#7f3289' }} />)}
          </div>
          <div style={{ fontSize: 44, fontWeight: 700 }}>Awaaz</div>
        </div>
        <div style={{ display: 'flex', fontSize: 68, fontWeight: 700, lineHeight: 1.05, maxWidth: 980 }}>
          Report a school visit by speaking, in Hindi, Kannada, Telugu or English.
        </div>
        <div style={{ display: 'flex', fontSize: 28, color: '#5c5670' }}>Each Mantra4Change programme sees its own dashboard.</div>
      </div>
    ),
    size,
  )
}
