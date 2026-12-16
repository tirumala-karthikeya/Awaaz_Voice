import type { Metadata } from 'next'
import { humanize } from '@/lib/format'

// Short names for the browser tab, so each view has its own title (WCAG 2.4.2).
// The page itself shows the names from the programme config.
const PROGRAMME: Record<string, string> = { all: 'All programmes', step: 'STEP', pbl: 'PBL', shikshagraha: 'Shikshagraha', missing_millions: 'Missing Millions' }
const VIEW: Record<string, string> = { mip: 'Improvement projects', cluster_visits: 'Cluster and CRP visits', stem_labs: 'STEM labs', brp_visits: 'BRP visits' }

type Params = { params: Promise<{ programme: string, view: string }> }

export async function generateMetadata({ params }: Params): Promise<Metadata> {
  const { programme, view } = await params
  return { title: `${PROGRAMME[programme] ?? humanize(programme)}: ${VIEW[view] ?? humanize(view)}` }
}

export default function ViewLayout({ children }: { children: React.ReactNode }) {
  return children
}
