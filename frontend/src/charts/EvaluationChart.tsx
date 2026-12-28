import { useEffect, useRef, useState } from "react"
import type { EvaluationPoint } from "./sample"

interface Props {
  points: EvaluationPoint[]
  /** Describes the chart in words for screen readers. */
  summary: string
  balanceName: string
  target?: number
  /** Marks the last point as the moment the account failed. */
  breach?: string
  height?: number
  /** Adds hover and arrow-key readout plus a table of the values. */
  explorable?: boolean
  /** What each point is, for the table of values. */
  pointName?: string
}

const money = (n: number) => `$${n.toLocaleString("en-US")}`
const MARGIN = { top: 16, right: 16, bottom: 30, left: 62 }

export default function EvaluationChart(props: Props) {
  const { points, summary, balanceName, target, breach, height = 300, explorable = false, pointName = "Day" } = props
  const boxRef = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(560)
  const [active, setActive] = useState<number | null>(null)

  useEffect(() => {
    const box = boxRef.current
    if (!box || typeof ResizeObserver === "undefined") return
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(240, entry.contentRect.width)))
    observer.observe(box)
    return () => observer.disconnect()
  }, [])

  const values = points.flatMap((p) => [p.balance, p.floor]).concat(target ?? [])
  const low = Math.floor((Math.min(...values) - 200) / 1000) * 1000
  const high = Math.ceil((Math.max(...values) + 200) / 1000) * 1000
  const plotWidth = width - MARGIN.left - MARGIN.right
  const plotHeight = height - MARGIN.top - MARGIN.bottom
  const x = (i: number) => MARGIN.left + (i / (points.length - 1)) * plotWidth
  const y = (v: number) => MARGIN.top + ((high - v) / (high - low)) * plotHeight

  const ticks = Array.from({ length: (high - low) / 1000 + 1 }, (_, i) => low + i * 1000)
  const last = points.length - 1
  const balancePath = points.map((p, i) => `${i ? "L" : "M"}${x(i)},${y(p.balance)}`).join("")
  const floorPath = points.map((p, i) => `${i ? "L" : "M"}${x(i)},${y(p.floor)}`).join("")

  function pick(clientX: number) {
    const left = boxRef.current?.getBoundingClientRect().left ?? 0
    const i = Math.round(((clientX - left - MARGIN.left) / plotWidth) * last)
    setActive(Math.min(last, Math.max(0, i)))
  }

  function onKeyDown(e: React.KeyboardEvent) {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key]
    if (!step) return
    e.preventDefault()
    setActive((i) => Math.min(last, Math.max(0, (i ?? (step > 0 ? -1 : last + 1)) + step)))
  }

  const interaction = explorable
    ? {
        tabIndex: 0,
        onPointerMove: (e: React.PointerEvent) => pick(e.clientX),
        onPointerDown: (e: React.PointerEvent) => pick(e.clientX),
        onPointerLeave: () => setActive(null),
        onKeyDown,
        onBlur: () => setActive(null),
      }
    : {}
  const shown = active === null ? null : points[active]

  return (
    <figure>
      <ul className="mb-2 flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted" aria-hidden="true">
        <LegendItem name={balanceName} className="stroke-brand" />
        <LegendItem name="Drawdown floor" className="stroke-loss" dash="6 4" />
        {target !== undefined && <LegendItem name="Target" className="stroke-muted" dash="2 3" />}
      </ul>
      <div ref={boxRef} className="relative" style={{ height }}>
        <svg
          width={width}
          height={height}
          role="img"
          aria-label={summary}
          className="absolute inset-0 touch-pan-y"
          {...interaction}
        >
          {ticks.map((tick) => (
            <g key={tick}>
              <line x1={MARGIN.left} x2={width - MARGIN.right} y1={y(tick)} y2={y(tick)} className="stroke-line" />
              <text x={MARGIN.left - 10} y={y(tick) + 5} textAnchor="end" className="fill-muted text-sm tabular-nums">
                {money(tick)}
              </text>
            </g>
          ))}
          <text x={MARGIN.left} y={height - 6} className="fill-muted text-sm">
            {points[0].label}
          </text>
          <text x={width - MARGIN.right} y={height - 6} textAnchor="end" className="fill-muted text-sm">
            {points[last].label}
          </text>

          {target !== undefined && (
            <line
              x1={MARGIN.left}
              x2={width - MARGIN.right}
              y1={y(target)}
              y2={y(target)}
              className="stroke-muted"
              strokeWidth="1.5"
              strokeDasharray="2 3"
            />
          )}
          <path d={floorPath} fill="none" className="stroke-loss" strokeWidth="2" strokeDasharray="6 4" />
          <path d={balancePath} fill="none" className="stroke-brand" strokeWidth="2.5" strokeLinejoin="round" />

          {active !== null && (
            <line x1={x(active)} x2={x(active)} y1={MARGIN.top} y2={height - MARGIN.bottom} className="stroke-muted" />
          )}
          {breach ? (
            <g>
              <circle cx={x(last)} cy={y(points[last].balance)} r="8" className="fill-loss stroke-surface" strokeWidth="2" />
              <path
                d={`M${x(last) - 3},${y(points[last].balance) - 3}l6,6m0,-6l-6,6`}
                className="stroke-surface"
                strokeWidth="2"
              />
              <text
                x={x(last)}
                y={y(points[last].balance) + 28}
                textAnchor="end"
                className="fill-ink stroke-surface text-sm font-semibold"
                strokeWidth="6"
                strokeLinejoin="round"
                paintOrder="stroke"
              >
                {breach}
              </text>
            </g>
          ) : (
            <circle
              cx={x(last)}
              cy={y(points[last].balance)}
              r="6"
              className="fill-brand stroke-surface"
              strokeWidth="2"
            />
          )}
        </svg>
        {shown && active !== null && (
          <div
            className="pointer-events-none absolute top-0 rounded-control bg-navy px-3 py-2 text-sm whitespace-nowrap text-white tabular-nums"
            style={active > last / 2 ? { right: width - x(active) + 10 } : { left: x(active) + 10 }}
          >
            <strong>{shown.label}</strong>
            <br />
            {balanceName}: {money(shown.balance)}
            <br />
            Floor: {money(shown.floor)}
          </div>
        )}
      </div>
      {explorable && (
        <>
          <p className="sr-only" role="status">
            {shown && `${shown.label}: ${balanceName} ${money(shown.balance)}, floor ${money(shown.floor)}`}
          </p>
          <details className="mt-3 text-sm">
            <summary className="flex min-h-11 items-center font-medium text-brand underline underline-offset-4">
              Show these numbers as a table
            </summary>
            <table className="w-full max-w-md text-left tabular-nums">
              <thead>
                <tr className="border-b border-line">
                  <th className="py-2 font-semibold">{pointName}</th>
                  <th className="py-2 text-right font-semibold">{balanceName}</th>
                  <th className="py-2 text-right font-semibold">Floor</th>
                </tr>
              </thead>
              <tbody>
                {points.map((p) => (
                  <tr key={p.label} className="border-b border-line">
                    <td className="py-1.5">{p.label}</td>
                    <td className="py-1.5 text-right">{money(p.balance)}</td>
                    <td className="py-1.5 text-right">{money(p.floor)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        </>
      )}
    </figure>
  )
}

function LegendItem({ name, className, dash }: { name: string; className: string; dash?: string }) {
  return (
    <li className="flex items-center gap-2">
      <svg width="24" height="4">
        <line x1="0" x2="24" y1="2" y2="2" strokeWidth="3" strokeDasharray={dash} className={className} />
      </svg>
      {name}
    </li>
  )
}
