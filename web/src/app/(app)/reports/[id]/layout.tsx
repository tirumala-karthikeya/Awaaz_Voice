import type { Metadata } from 'next'

type Params = { params: Promise<{ id: string }> }

export async function generateMetadata({ params }: Params): Promise<Metadata> {
  const { id } = await params
  return { title: `Report ${id}` }
}

export default function ReportLayout({ children }: { children: React.ReactNode }) {
  return children
}
