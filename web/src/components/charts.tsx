'use client'

import { useEffect, useRef, useState } from 'react'
import type { Chart } from '@/lib/types'
import { cn } from '@/shared/ui/cn'
import { ChartIcon, TableIcon } from '@/shared/ui/icons'

/**
 * Hand-built SVG charts following the dataviz method:
 * bars <= 24px with 4px rounded data-ends, 2px surface gaps, 2px lines,
 * >= 8px ringed markers, solid hairline grid, selective labels, a legend for
 * 2+ series, hover AND keyboard tooltips, and a table view for every chart.
 * Colours come from the validated tokens in globals.css.
 */

const CATEGORICAL = ['var(--series-1)', 'var(--series-2)']
const ORDINAL = ['var(--ordinal-1)', 'var(--ordinal-2)', 'var(--ordinal-3)']
const ORDINAL_INK = ['var(--ink)', '#ffffff', '#ffffff'] // label colour inside each ordinal fill
const fmt = (n: number) => (Number.isInteger(n) ? n.toLocaleString('en-IN') : n.toFixed(1))

function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    const el = ref.current
    if (!el)
      return
    const ro = new ResizeObserver(([e]) => setWidth(Math.floor(e.contentRect.width)))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  return [ref, width] as const
}

export function niceTicks(min: number, max: number, count = 4): number[] {
  const span = max - min || 1
  const raw = span / count
  const mag = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => s >= raw) ?? raw
  const start = Math.floor(min / step) * step
  const ticks: number[] = []
  // Keep going until a tick sits at or above the largest value, so no mark leaves the plot.
  for (let v = start; ticks.length === 0 || ticks[ticks.length - 1] < max; v += step)
    ticks.push(Number(v.toFixed(6)))
  return ticks
}

type Tip = { left: number, top: number, title: string, rows: { name: string, value: number, color: string }[] } | null

function Tooltip({ tip }: { tip: Tip }) {
  if (!tip)
    return null
  return (
    <div
      role="status"
      className="pointer-events-none absolute z-10 min-w-[8rem] -translate-x-1/2 -translate-y-full rounded border border-line bg-surface px-3 py-2 text-xs shadow-[0_2px_8px_rgba(30,38,34,0.12)]"
      style={{ left: tip.left, top: tip.top - 8 }}
    >
      <p className="mb-1 text-muted">{tip.title}</p>
      {tip.rows.map(r => (
        <p key={r.name} className="flex items-center gap-2">
          <span className="h-0.5 w-3 rounded-full" style={{ background: r.color }} aria-hidden />
          <span className="text-sm font-semibold text-ink">{fmt(r.value)}</span>
          <span className="text-muted">{r.name}</span>
        </p>
      ))}
    </div>
  )
}

function Legend({ items, shape }: { items: { name: string, color: string }[], shape: 'rect' | 'line' }) {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
      {items.map(i => (
        <li key={i.name} className="flex items-center gap-1.5">
          <span className={shape === 'rect' ? 'h-2.5 w-2.5 rounded-sm' : 'h-0.5 w-3.5 rounded-full'} style={{ background: i.color }} aria-hidden />
          {i.name}
        </li>
      ))}
    </ul>
  )
}

function DataTableView({ chart }: { chart: Chart }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="sr-only">{chart.title}</caption>
        <thead>
          <tr className="border-b border-line text-left text-xs text-muted">
            <th scope="col" className="py-2 pr-4 font-semibold">{chart.type === 'line' ? 'Month' : 'Group'}</th>
            {chart.series.map(s => <th key={s.name} scope="col" className="py-2 pr-4 text-right font-semibold">{s.name}</th>)}
          </tr>
        </thead>
        <tbody>
          {chart.x.map((x, i) => (
            <tr key={x} className="border-b border-line last:border-0">
              <th scope="row" className="py-2 pr-4 text-left font-normal">{x}</th>
              {chart.series.map(s => <td key={s.name} className="py-2 pr-4 text-right">{fmt(s.data[i])}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

const PLOT_H = 220
const AXIS_H = 28
const LEFT = 40

function GroupedBars({ chart, width }: { chart: Chart, width: number }) {
  const [tip, setTip] = useState<Tip>(null)
  const max = Math.max(1, ...chart.series.flatMap(s => s.data))
  const ticks = niceTicks(0, max)
  const top = ticks[ticks.length - 1]
  const y = (v: number) => 12 + PLOT_H - (v / top) * PLOT_H
  const plotW = width - LEFT - 8
  const band = plotW / chart.x.length
  const barW = Math.min(24, (band * 0.6 - 2 * (chart.series.length - 1)) / chart.series.length)
  const groupW = chart.series.length * barW + (chart.series.length - 1) * 2
  const labelCaps = chart.x.length * chart.series.length <= 12

  return (
    <div className="relative">
      <svg width={width} height={PLOT_H + AXIS_H + 12} role="group" aria-label={`${chart.title}. Use the table view for all values.`}>
        {ticks.map(t => (
          <g key={t}>
            <line x1={LEFT} x2={width - 8} y1={y(t)} y2={y(t)} stroke="var(--line)" />
            <text x={LEFT - 8} y={y(t) + 4} textAnchor="end" className="fill-muted text-[11px]">{fmt(t)}</text>
          </g>
        ))}
        {chart.x.map((x, i) => {
          const gx = LEFT + i * band + (band - groupW) / 2
          return (
            <g key={x}>
              {chart.series.map((s, j) => {
                const v = s.data[i]
                const bx = gx + j * (barW + 2)
                const h = Math.max(0, y(0) - y(v))
                const r = Math.min(4, h)
                const show = () => setTip({ left: bx + barW / 2, top: y(v), title: x, rows: [{ name: s.name, value: v, color: CATEGORICAL[j] }] })
                return (
                  <g key={s.name}>
                    <path
                      className="chart-mark"
                      d={`M${bx},${y(0)} V${y(v) + r} Q${bx},${y(v)} ${bx + r},${y(v)} H${bx + barW - r} Q${bx + barW},${y(v)} ${bx + barW},${y(v) + r} V${y(0)} Z`}
                      fill={CATEGORICAL[j]}
                      opacity={tip && tip.title === x && tip.rows[0].name === s.name ? 0.85 : 1}
                    />
                    {labelCaps && <text x={bx + barW / 2} y={y(v) - 6} textAnchor="middle" className="fill-ink text-[11px] font-semibold">{fmt(v)}</text>}
                    <rect
                      x={bx - 4}
                      y={12}
                      width={barW + 8}
                      height={PLOT_H}
                      fill="transparent"
                      tabIndex={0}
                      role="img"
                      aria-label={`${x}, ${s.name}: ${fmt(v)}`}
                      onMouseEnter={show}
                      onFocus={show}
                      onMouseLeave={() => setTip(null)}
                      onBlur={() => setTip(null)}
                    />
                  </g>
                )
              })}
              <text x={LEFT + i * band + band / 2} y={PLOT_H + 12 + 20} textAnchor="middle" className="fill-ink text-xs">{x}</text>
            </g>
          )
        })}
        <line x1={LEFT} x2={width - 8} y1={y(0)} y2={y(0)} stroke="var(--line-strong)" />
      </svg>
      <Tooltip tip={tip} />
    </div>
  )
}

/** One or two series on one scale (never two axes). Each line ends in its latest value. */
function LineChart({ chart, width }: { chart: Chart, width: number }) {
  const [active, setActive] = useState<number | null>(null)
  const series = chart.series.slice(0, 2)
  const values = [...series.flatMap(s => s.data), ...(chart.target != null ? [chart.target] : [])]
  const lo = Math.min(...values)
  const hi = Math.max(...values)
  const pad = (hi - lo) * 0.15 || 1
  const ticks = niceTicks(lo - pad, hi + pad)
  const t0 = ticks[0]
  const t1 = ticks[ticks.length - 1]
  const y = (v: number) => 12 + PLOT_H - ((v - t0) / (t1 - t0)) * PLOT_H
  const right = 56
  const plotW = width - LEFT - right
  const x = (i: number) => LEFT + (chart.x.length === 1 ? plotW / 2 : (i / (chart.x.length - 1)) * plotW)
  const last = chart.x.length - 1
  // The higher line's latest value sits above its point, the lower one's below, so the two never collide.
  const top = series.length > 1 && series[1].data[last] > series[0].data[last] ? 1 : 0
  const latest = (i: number) => series.map(s => `${s.name} ${fmt(s.data[i])}`).join(', ')

  const onMove = (e: React.PointerEvent<SVGRectElement>) => {
    const box = e.currentTarget.getBoundingClientRect()
    const px = e.clientX - box.left
    const i = Math.round((px / box.width) * (chart.x.length - 1))
    setActive(Math.max(0, Math.min(last, i)))
  }
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowRight')
      setActive(a => Math.min(last, (a ?? -1) + 1))
    if (e.key === 'ArrowLeft')
      setActive(a => Math.max(0, (a ?? last + 1) - 1))
  }

  return (
    <div className="relative">
      <svg width={width} height={PLOT_H + AXIS_H + 12} role="group" aria-label={`${chart.title}. Latest: ${latest(last)}. Use the table view for all values.`}>
        {ticks.map(t => (
          <g key={t}>
            <line x1={LEFT} x2={width - right} y1={y(t)} y2={y(t)} stroke="var(--line)" />
            <text x={LEFT - 8} y={y(t) + 4} textAnchor="end" className="fill-muted text-[11px]">{fmt(t)}</text>
          </g>
        ))}
        {chart.target != null && (
          <g>
            <line x1={LEFT} x2={width - right} y1={y(chart.target)} y2={y(chart.target)} stroke="var(--ink)" strokeWidth={1} strokeDasharray="4 4" />
            {/* At the start of the line, away from the latest values at the end. */}
            <text x={LEFT + 6} y={y(chart.target) - 6} className="fill-muted text-[11px] font-semibold">
              Target
              {' '}
              {fmt(chart.target)}
            </text>
          </g>
        )}
        {active !== null && <line x1={x(active)} x2={x(active)} y1={12} y2={12 + PLOT_H} stroke="var(--line-strong)" />}
        {series.map((s, j) => (
          <g key={s.name}>
            <polyline points={s.data.map((v, i) => `${x(i)},${y(v)}`).join(' ')} fill="none" stroke={CATEGORICAL[j]} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" className="chart-mark" />
            {s.data.map((v, i) => (
              <circle key={i} cx={x(i)} cy={y(v)} r={i === active || i === last ? 5 : 4} fill={CATEGORICAL[j]} stroke="var(--surface)" strokeWidth={2} className="chart-mark" />
            ))}
            <text x={x(last)} y={y(s.data[last]) + (series.length > 1 && j !== top ? 20 : -12)} textAnchor="middle" className="fill-ink text-xs font-semibold">{fmt(s.data[last])}</text>
          </g>
        ))}
        {chart.x.map((m, i) => <text key={m} x={x(i)} y={PLOT_H + 12 + 20} textAnchor="middle" className="fill-ink text-xs">{m}</text>)}
        <rect
          x={LEFT - 12}
          y={12}
          width={plotW + 24}
          height={PLOT_H}
          fill="transparent"
          tabIndex={0}
          role="slider"
          aria-label={`${chart.title}: use left and right arrow keys to read each month`}
          aria-valuemin={0}
          aria-valuemax={last}
          aria-valuenow={active ?? last}
          aria-valuetext={`${chart.x[active ?? last]}: ${latest(active ?? last)}`}
          onPointerMove={onMove}
          onPointerLeave={() => setActive(null)}
          onFocus={() => setActive(last)}
          onBlur={() => setActive(null)}
          onKeyDown={onKey}
        />
      </svg>
      {active !== null && (
        <Tooltip tip={{
          left: x(active),
          top: Math.min(...series.map(s => y(s.data[active]))),
          title: chart.x[active],
          rows: series.map((s, j) => ({ name: s.name, value: s.data[active], color: CATEGORICAL[j] })),
        }}
        />
      )}
    </div>
  )
}

const ROW_H_ABOVE = 50

function StackedRows({ chart, width }: { chart: Chart, width: number }) {
  const [tip, setTip] = useState<Tip>(null)
  // On a narrow screen each label sits above its bar, so long names are never cut off.
  const above = width < 480
  const labelW = above ? 0 : Math.min(170, width * 0.38)
  const totals = chart.x.map((_, i) => chart.series.reduce((a, s) => a + s.data[i], 0))
  const max = Math.max(1, ...totals)
  const plotW = width - labelW - 44
  const rowH = above ? ROW_H_ABOVE : 34
  const barH = 22
  // A single count per row (how often each answer came up) is not a scale: it takes the series colour.
  const fills = chart.series.length === 1 ? ['var(--series-1)'] : ORDINAL
  const inks = chart.series.length === 1 ? ['#ffffff'] : ORDINAL_INK
  return (
    <div className="relative">
      <svg width={width} height={chart.x.length * rowH + 4} role="group" aria-label={`${chart.title}. Use the table view for all values.`}>
        {chart.x.map((label, i) => {
          let cursor = labelW
          const yy = i * rowH + (above ? 20 : (rowH - barH) / 2)
          return (
            <g key={label}>
              <text x={above ? 0 : labelW - 10} y={above ? yy - 6 : yy + barH / 2 + 4} textAnchor={above ? 'start' : 'end'} className="fill-ink text-xs">
                {label.charAt(0).toUpperCase() + label.slice(1)}
              </text>
              {chart.series.map((s, j) => {
                const v = s.data[i]
                if (!v)
                  return null
                const w = (v / max) * plotW
                const segX = cursor
                cursor += w
                const drawW = Math.max(0, w - 2) // 2px surface gap
                const show = () => setTip({ left: segX + drawW / 2, top: yy, title: label, rows: [{ name: s.name, value: v, color: fills[j] }] })
                return (
                  <g key={s.name}>
                    <rect x={segX} y={yy} width={drawW} height={barH} rx={j === chart.series.length - 1 || !chart.series.slice(j + 1).some(n => n.data[i]) ? 4 : 0} fill={fills[j]} className="chart-mark" />
                    {chart.series.length > 1 && drawW >= 26 && <text x={segX + 7} y={yy + barH / 2 + 4} className="text-[11px] font-semibold" fill={inks[j]}>{v}</text>}
                    <rect
                      x={segX}
                      y={yy - 4}
                      width={Math.max(drawW, 8)}
                      height={barH + 8}
                      fill="transparent"
                      tabIndex={0}
                      role="img"
                      aria-label={`${label}, ${s.name}: ${v}`}
                      onMouseEnter={show}
                      onFocus={show}
                      onMouseLeave={() => setTip(null)}
                      onBlur={() => setTip(null)}
                    />
                  </g>
                )
              })}
              <text x={cursor + 6} y={yy + barH / 2 + 4} className="fill-muted text-xs">{totals[i]}</text>
            </g>
          )
        })}
      </svg>
      <Tooltip tip={tip} />
    </div>
  )
}

export function ChartPanel({ chart, stale, id = `chart-${chart.key}` }: { chart: Chart, stale?: boolean, id?: string }) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const [asTable, setAsTable] = useState(false)
  const legend = chart.series.length < 2
    ? []
    : chart.series.map((s, i) => ({ name: s.name, color: chart.type === 'stacked' ? ORDINAL[i] : CATEGORICAL[i] }))
  const height = chart.type === 'stacked' ? chart.x.length * 34 + 4 : PLOT_H + AXIS_H + 12

  return (
    <section className="min-w-0 rounded-lg border border-line bg-surface p-5" aria-labelledby={id}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 id={id} className="text-base">{chart.title}</h2>
          <p className="text-xs text-muted">{chart.subtitle}</p>
        </div>
        <button
          type="button"
          onClick={() => setAsTable(t => !t)}
          aria-pressed={asTable}
          className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded px-2 text-xs font-semibold text-action hover:bg-paper"
        >
          {asTable ? <ChartIcon width={16} height={16} /> : <TableIcon width={16} height={16} />}
          {asTable ? 'Show chart' : 'Show table'}
        </button>
      </div>
      {legend.length > 0 && !asTable && <div className="mt-3"><Legend items={legend} shape={chart.type === 'line' ? 'line' : 'rect'} /></div>}
      <div ref={ref} className={cn('mt-3 transition-opacity', stale && 'opacity-60')} style={asTable ? undefined : { minHeight: height }}>
        {!chart.x.length
          ? <p className="py-10 text-center text-sm text-muted">No reports in this period yet.</p>
          : asTable
            ? <DataTableView chart={chart} />
            : width > 0 && (chart.type === 'line'
              ? <LineChart chart={chart} width={width} />
              : chart.type === 'stacked'
                ? <StackedRows chart={chart} width={width} />
                : <GroupedBars chart={chart} width={width} />)}
      </div>
    </section>
  )
}
