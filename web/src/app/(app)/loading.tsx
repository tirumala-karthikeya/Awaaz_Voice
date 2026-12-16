import { PageLoader } from '@/shared/ui/voice-loader'

/** Shown while a signed-in page loads: the Awaaz mark speaking. */
export default function Loading() {
  return <PageLoader label="Loading Awaaz" />
}
