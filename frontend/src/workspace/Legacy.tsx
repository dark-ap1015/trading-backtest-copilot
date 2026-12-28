import { useParams } from "react-router"
import { useLoad } from "./api"
import { Alert } from "./fields"

interface LegacyRun {
  strategy: string
  ticker: string
  start_date: string
  end_date: string
  stats: string
  explanation: string
  trades: Record<string, unknown>[]
}

export default function Legacy() {
  const { id } = useParams()
  const { data, error } = useLoad<LegacyRun>(`/backtest/${id}`)
  if (!data) {
    return (
      <div className="container-page py-16">
        {error ? <Alert message={error} /> : <p role="status" className="text-muted">Loading...</p>}
      </div>
    )
  }
  const columns = Object.keys(data.trades[0] ?? {})
  return (
    <div className="container-page space-y-5 py-8">
      <div>
        <p className="sample-tag">Legacy</p>
        <h1 className="mt-2 text-[28px] leading-tight lg:text-[38px]">
          {data.ticker}, {data.start_date} to {data.end_date}
        </h1>
        <p className="mt-2 text-muted">
          Made by the old stock backtester with different calculations. It can't be compared with prop firm tests.
        </p>
      </div>
      <p>{data.strategy}</p>
      <pre className="overflow-auto rounded-card bg-surface p-4 text-sm" tabIndex={0}>
        {data.stats}
      </pre>
      <p className="whitespace-pre-wrap">{data.explanation}</p>
      {columns.length > 0 && (
        <div className="max-h-96 overflow-auto rounded-card bg-surface p-4" tabIndex={0} role="region" aria-label="Trades">
          <table className="w-full text-left text-sm tabular-nums">
            <thead>
              <tr className="border-b border-line">
                {columns.map((c) => (
                  <th key={c} className="py-2 pr-3 font-semibold">
                    {c.replaceAll("_", " ")}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.trades.map((row, i) => (
                <tr key={i} className="border-b border-line">
                  {columns.map((c) => (
                    <td key={c} className="py-1.5 pr-3">
                      {String(row[c])}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
