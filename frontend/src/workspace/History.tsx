import { useState } from "react"
import { Link } from "react-router"
import { useLoad } from "./api"
import { Alert } from "./fields"
import type { RunSummary } from "./types"

interface Legacy {
  id: number
  strategy: string
  ticker: string
  start_date: string
  end_date: string
}

function outcome(run: RunSummary) {
  if (run.status === "failed") return "Didn't finish"
  if (!run.verdict) return "Running"
  return run.verdict.trades === 0 ? "No trades" : `Passed ${run.verdict.historical_pass_rate_percent}%`
}

/** Saved tests. Two can be ticked and compared. */
export default function History({ onOpen }: { onOpen: () => void }) {
  const runs = useLoad<RunSummary[]>("/runs")
  const legacy = useLoad<Legacy[]>("/backtest/history")
  const [picked, setPicked] = useState<number[]>([])

  if (runs.error) return <Alert message={runs.error} />
  if (!runs.data) return <p className="text-muted">Loading history...</p>

  return (
    <>
      {runs.data.length === 0 && <p className="text-muted">No tests yet. Your tests will appear here.</p>}
      {picked.length === 2 && (
        <Link className="btn-primary mb-3 w-full" to={`/app/compare?a=${Math.min(...picked)}&b=${Math.max(...picked)}`} onClick={onOpen}>
          Compare the two ticked
        </Link>
      )}
      {runs.data.length > 1 && picked.length < 2 && <p className="mb-2 text-sm text-muted">Tick two finished tests to compare them.</p>}
      <ul className="divide-y divide-line border-y border-line">
        {runs.data.map((run) => (
          <li key={run.id} className="flex items-start gap-3 py-2">
            <label className="flex min-h-11 min-w-11 items-center justify-center">
              <span className="sr-only">
                Compare test {run.id}, {run.name}
              </span>
              <input
                type="checkbox"
                className="size-5 accent-brand"
                disabled={run.status !== "done" || (picked.length === 2 && !picked.includes(run.id))}
                checked={picked.includes(run.id)}
                onChange={(e) => setPicked(e.target.checked ? [...picked, run.id] : picked.filter((id) => id !== run.id))}
              />
            </label>
            <Link to={`/app/runs/${run.id}`} onClick={onOpen} className="block flex-1 rounded-control px-1 py-1 hover:bg-brand-tint">
              <span className="block font-semibold">
                {run.name}
                {run.kind === "final_check" && " (final check)"}
              </span>
              <span className="block text-sm text-muted">
                {run.symbol} · {run.account} · {new Date(run.created_at).toLocaleDateString()}
              </span>
              <span className="block text-sm font-medium">
                {outcome(run)}
                {run.synthetic_prices && " · synthetic prices"}
              </span>
            </Link>
          </li>
        ))}
      </ul>
      {legacy.data && legacy.data.length > 0 && (
        <>
          <h3 className="mt-6 mb-1 text-lg">Legacy</h3>
          <p className="mb-2 text-sm text-muted">From the old stock backtester. Read only.</p>
          <ul className="divide-y divide-line border-y border-line">
            {legacy.data.map((item) => (
              <li key={item.id}>
                <Link to={`/app/legacy/${item.id}`} onClick={onOpen} className="block min-h-11 px-1 py-2 hover:bg-brand-tint">
                  <span className="block font-semibold">
                    {item.ticker} · {item.start_date} to {item.end_date}
                  </span>
                  <span className="block truncate text-sm text-muted">{item.strategy}</span>
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  )
}
