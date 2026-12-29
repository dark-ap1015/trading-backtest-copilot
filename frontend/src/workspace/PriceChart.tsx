import { CandlestickSeries, ColorType, createChart, createSeriesMarkers, type AutoscaleInfo, type UTCTimestamp } from "lightweight-charts"
import { useEffect, useMemo, useRef } from "react"
import { useLoad } from "./api"
import { Alert } from "./fields"
import { money, signed } from "./format"
import type { TradeRow } from "./types"

export interface PriceWindow {
  bar_minutes: number
  bars: { time: number; open: number; high: number; low: number; close: number }[]
  entry_bar: number
  exit_bar: number
}

const token = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(`--color-${name}`).trim()

/** The demo's charts are saved with it, one window per trade number: each bar is [time, open, high, low, close]. */
export type SavedWindows = Record<string, Omit<PriceWindow, "bars"> & { bars: number[][] }>

/** The chart for a trade, from the server or, on the demo page, from the saved file. */
export default function PriceChart({ runId, saved, trade }: { runId: number; saved?: SavedWindows; trade: TradeRow }) {
  if (!saved) return <Fetched runId={runId} trade={trade} />
  return <Saved window={saved[String(trade.number)]} trade={trade} />
}

function Fetched({ runId, trade }: { runId: number; trade: TradeRow }) {
  const { data, error } = useLoad<PriceWindow>(`/runs/${runId}/chart?trade=${trade.number}`)
  return <Candles data={data} error={error} trade={trade} />
}

function Saved({ window, trade }: { window: SavedWindows[string]; trade: TradeRow }) {
  const data = useMemo(
    () => ({ ...window, bars: window.bars.map(([time, open, high, low, close]) => ({ time, open, high, low, close })) }),
    [window],
  )
  return <Candles data={data} error={null} trade={trade} synthetic />
}

function Candles({ data, error, trade, synthetic }: { data: PriceWindow | null; error: string | null; trade: TradeRow; synthetic?: boolean }) {
  const box = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!data || !box.current) return
    const chart = createChart(box.current, {
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: token("surface") }, textColor: token("muted") },
      grid: { vertLines: { visible: false }, horzLines: { color: token("line") } },
      timeScale: { timeVisible: true, secondsVisible: false },
    })
    const series = chart.addSeries(CandlestickSeries, {
      upColor: token("surface"),
      borderUpColor: token("profit"),
      wickUpColor: token("profit"),
      downColor: token("loss"),
      borderDownColor: token("loss"),
      wickDownColor: token("loss"),
      priceLineVisible: false,
      lastValueVisible: false,
      // Keep the stop and target on screen even when price never got near them.
      autoscaleInfoProvider: (original: () => AutoscaleInfo | null) => {
        const info = original()
        if (!info?.priceRange) return info
        const levels = [trade.stop, trade.target ?? trade.stop]
        const { minValue, maxValue } = info.priceRange
        return { ...info, priceRange: { minValue: Math.min(minValue, ...levels), maxValue: Math.max(maxValue, ...levels) } }
      },
    })
    series.setData(data.bars.map((bar) => ({ ...bar, time: bar.time as UTCTimestamp })))
    series.createPriceLine({ price: trade.stop, color: token("loss"), lineStyle: 2, title: "Stop" })
    if (trade.target !== null) series.createPriceLine({ price: trade.target, color: token("profit"), lineStyle: 2, title: "Target" })
    const long = trade.direction === "long"
    createSeriesMarkers(series, [
      { time: data.entry_bar as UTCTimestamp, position: long ? "belowBar" : "aboveBar", shape: long ? "arrowUp" : "arrowDown", color: token("brand"), text: "Entry" },
      { time: data.exit_bar as UTCTimestamp, position: long ? "aboveBar" : "belowBar", shape: "circle", color: token("ink"), text: "Exit" },
    ])
    chart.timeScale().fitContent()
    chart.timeScale().subscribeSizeChange(() => chart.timeScale().fitContent())
    return () => chart.remove()
  }, [data, trade])

  const summary = `Trade ${trade.number}: ${trade.direction} ${trade.contracts} at ${money(trade.entry_price).slice(1)} on ${trade.entry_time}, closed at ${money(trade.exit_price).slice(1)} on ${trade.exit_time} (${trade.exit_reason}), ${signed(trade.net)} after costs.`
  return (
    <figure>
      <figcaption className="mb-2 text-sm tabular-nums">
        {synthetic && <span className="sample-tag mr-2">Synthetic prices</span>}
        {summary}
      </figcaption>
      <Alert message={error} />
      {!error && (
        <div className="relative h-80">
          {!data && <p role="status" className="text-muted">Loading prices...</p>}
          <div ref={box} className="absolute inset-0" role="img" aria-label={summary} />
        </div>
      )}
      {data && (
        <p className="mt-1 text-sm text-muted">
          {data.bar_minutes}-minute bars, New York time. Charts by{" "}
          <a className="link" href="https://www.tradingview.com/" target="_blank" rel="noreferrer">
            TradingView
          </a>
          .
        </p>
      )}
    </figure>
  )
}
