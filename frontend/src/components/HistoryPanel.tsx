import { useEffect, useState } from "react"
import { apiUrl } from "../config/api"

interface HistoryItem {
  id: number
  strategy: string
  ticker: string
  start_date: string
  end_date: string
  created_at: string
}

interface HistoryPanelProps {
  onSelect: (id: number) => void
}

export default function HistoryPanel({ onSelect }: HistoryPanelProps) {
  const [history, setHistory] = useState<HistoryItem[] | "loading" | "failed">("loading")

  useEffect(() => {
    fetch(apiUrl("/backtest/history"), { credentials: "include" })
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error("History request failed"))))
      .then(setHistory)
      .catch(() => setHistory("failed"))
  }, [])

  if (history === "loading") return <p className="text-muted">Loading history...</p>
  if (history === "failed")
    return <p className="text-loss">We couldn't load your history. Close this panel and open it again.</p>
  if (history.length === 0) return <p className="text-muted">No backtests yet. Your finished tests will appear here.</p>

  return (
    <ul className="divide-y divide-line border-y border-line">
      {history.map((item) => (
        <li key={item.id}>
          <button type="button" onClick={() => onSelect(item.id)} className="w-full px-1 py-3 text-left hover:bg-brand-tint">
            <span className="block font-semibold">
              {item.ticker} · {item.start_date} to {item.end_date}
            </span>
            <span className="block truncate text-sm text-muted">{item.strategy}</span>
          </button>
        </li>
      ))}
    </ul>
  )
}
