import { useState } from "react"
import { apiUrl } from "../config/api"

interface Trade {
  [key: string]: string
}

interface TradeReplayProps {
  trades: Trade[]
  strategy: string
  ticker: string
}

function formatValue(val: string | undefined): string {
  if (val === undefined) return "—"
  const num = Number(val)
  if (Number.isNaN(num)) return val
  return num.toLocaleString(undefined, { maximumFractionDigits: 2 })
}

/** The backtest reports returns as fractions, so 0.05 means 5%. */
function formatReturn(val: string | undefined): string {
  const num = Number(val)
  return val === undefined || Number.isNaN(num) ? "—" : `${formatValue(String(num * 100))}%`
}

export default function TradeReplay({ trades, strategy, ticker }: TradeReplayProps) {
  const [index, setIndex] = useState(0)
  const [commentary, setCommentary] = useState<string | null>(null)
  const [loadingCommentary, setLoadingCommentary] = useState(false)

  if (trades.length === 0) return null

  const trade = trades[index]
  const pnl = Number(trade["PnL"])
  const isWin = !Number.isNaN(pnl) && pnl > 0

  function goTo(newIndex: number) {
    setIndex(newIndex)
    setCommentary(null)   // reset commentary when changing trades
  }

  async function fetchCommentary() {
    setLoadingCommentary(true)
    try {
      const res = await fetch(apiUrl("/trade-commentary"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ strategy, ticker, trade }),
      })
      if (!res.ok) throw new Error("Commentary request failed")
      const data = await res.json()
      setCommentary(data.commentary)
    } catch {
      setCommentary("Could not load commentary for this trade.")
    } finally {
      setLoadingCommentary(false)
    }
  }

  return (
    <div style={{
      background: "var(--color-surface)",
      border: "1px solid var(--color-line)",
      borderRadius: "12px",
      padding: "1.5rem",
      marginBottom: "2rem",
    }}>
      {/* Header */}
      <div style={{
        display: "flex", justifyContent: "space-between",
        alignItems: "center", marginBottom: "1.25rem"
      }}>
        <h2 style={{ margin: 0, fontSize: "1rem", color: "var(--color-muted)" }}>
          Trade Replay
        </h2>
        <span style={{ fontSize: "0.875rem", color: "var(--color-muted)" }}>
          Trade {index + 1} of {trades.length}
        </span>
      </div>

      {/* Trade card */}
      <div style={{
        background: "var(--color-canvas)",
        borderRadius: "10px",
        padding: "1.25rem",
        marginBottom: "1.25rem",
        border: `1px solid ${isWin ? "var(--color-profit)" : "var(--color-loss)"}`,
      }}>
        <div style={{
          display: "flex", justifyContent: "space-between",
          alignItems: "center", marginBottom: "1rem"
        }}>
          <span style={{
            fontSize: "0.875rem", fontWeight: 600,
            padding: "0.25rem 0.6rem", borderRadius: "6px",
            background: isWin ? "#e2f3ec" : "#fdecec",
            color: isWin ? "var(--color-profit)" : "var(--color-loss)",
          }}>
            {isWin ? "WIN" : "LOSS"} · {trade["Direction"] ?? "—"}
          </span>
          <span style={{
            fontSize: "1.1rem", fontWeight: 700,
            color: isWin ? "var(--color-profit)" : "var(--color-loss)",
          }}>
            {formatReturn(trade["Return"])}
          </span>
        </div>

        <div style={{
          display: "grid", gridTemplateColumns: "1fr 1fr",
          gap: "0.75rem", fontSize: "0.9rem"
        }}>
          <div>
            <div style={{ color: "var(--color-muted)", fontSize: "0.875rem" }}>Entry</div>
            <div style={{ color: "var(--color-ink)" }}>
              {trade["Entry Timestamp"]?.slice(0, 16) ?? "—"}
            </div>
            <div style={{ color: "var(--color-muted)" }}>
              @ {formatValue(trade["Avg Entry Price"])}
            </div>
          </div>
          <div>
            <div style={{ color: "var(--color-muted)", fontSize: "0.875rem" }}>Exit</div>
            <div style={{ color: "var(--color-ink)" }}>
              {trade["Exit Timestamp"]?.slice(0, 16) ?? "—"}
            </div>
            <div style={{ color: "var(--color-muted)" }}>
              @ {formatValue(trade["Avg Exit Price"])}
            </div>
          </div>
          <div>
            <div style={{ color: "var(--color-muted)", fontSize: "0.875rem" }}>P&L</div>
            <div style={{ color: isWin ? "var(--color-profit)" : "var(--color-loss)" }}>
              ${formatValue(trade["PnL"])}
            </div>
          </div>
          <div>
            <div style={{ color: "var(--color-muted)", fontSize: "0.875rem" }}>Duration</div>
            <div style={{ color: "var(--color-ink)" }}>
              {trade["Duration"] ?? "—"}
            </div>
          </div>
        </div>
      </div>

      {/* Commentary section */}
      {commentary ? (
        <div style={{
          background: "var(--color-canvas)", borderRadius: "8px",
          padding: "1rem", marginBottom: "1.25rem",
          color: "var(--color-ink)", fontSize: "0.9rem", lineHeight: 1.6,
        }}>
          {commentary}
        </div>
      ) : (
        <button
          onClick={fetchCommentary}
          disabled={loadingCommentary}
          className="btn-secondary mb-5 w-full"
        >
          {loadingCommentary ? "Analyzing trade..." : "Click for more info"}
        </button>
      )}

      {/* Prev/Next controls */}
      <div style={{ display: "flex", gap: "0.75rem" }}>
        <button
          onClick={() => goTo(index - 1)}
          disabled={index === 0}
          className="btn-secondary flex-1"
        >
          ← Previous
        </button>
        <button
          onClick={() => goTo(index + 1)}
          disabled={index === trades.length - 1}
          className="btn-secondary flex-1"
        >
          Next →
        </button>
      </div>
    </div>
  )
}
