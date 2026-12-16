import { WaveMark } from '@/shared/ui/icons'

/** Awaaz wordmark: the waveform in chalk, the name set wide. For use on the band. */
export function Wordmark() {
  return (
    <span className="inline-flex items-center gap-2">
      <WaveMark className="text-chalk" width={22} height={22} />
      <span className="stretch-wide text-lg font-bold tracking-tight text-board-ink">Awaaz</span>
    </span>
  )
}
