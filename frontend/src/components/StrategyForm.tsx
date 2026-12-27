import { useState } from "react"

export interface StrategyInput {
  strategy: string
  ticker: string
  start: string
  end: string
}

interface StrategyFormProps {
  onSubmit: (data: StrategyInput) => void
  error: string | null
  /** Fills the form in, so a new user can run something straight away. */
  showExample: boolean
}

const EMPTY: StrategyInput = { strategy: "", ticker: "", start: "", end: "" }
const EXAMPLE: StrategyInput = {
  strategy: "Buy when the 20-day moving average crosses above the 50-day moving average. Sell when it crosses back below.",
  ticker: "SPY",
  start: "2023-01-01",
  end: "2024-12-31",
}

export default function StrategyForm({ onSubmit, error, showExample }: StrategyFormProps) {
  const [form, setForm] = useState(showExample ? EXAMPLE : EMPTY)
  const incomplete = Object.values(form).some((value) => !value.trim())

  function handleChange(e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) {
    setForm({ ...form, [e.target.name]: e.target.value })
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!incomplete) onSubmit({ ...form, ticker: form.ticker.trim().toUpperCase() })
  }

  return (
    <div className="container-page max-w-[704px] py-10 lg:py-14">
      <h1 className="text-[32px] leading-tight tracking-tight lg:text-[38px]">Describe your strategy</h1>
      <p className="mt-2 text-muted">
        {showExample
          ? "We filled in an example so you can run one now. Change anything you like."
          : "Write it the way you'd explain it to another trader."}
      </p>

      <div role="alert">
        {error && <p className="mt-5 rounded-control bg-[#fdecec] px-4 py-3 font-medium break-words text-loss">{error}</p>}
      </div>

      <form onSubmit={handleSubmit} className="mt-7 grid gap-5 sm:grid-cols-3">
        <div className="sm:col-span-3">
          <label htmlFor="strategy" className="label">
            Strategy
          </label>
          <textarea id="strategy" name="strategy" rows={5} value={form.strategy} onChange={handleChange} className="field" />
        </div>
        <div>
          <label htmlFor="ticker" className="label">
            Stock or ETF symbol
          </label>
          <input id="ticker" name="ticker" value={form.ticker} onChange={handleChange} className="field uppercase" />
        </div>
        <div>
          <label htmlFor="start" className="label">
            Start date
          </label>
          <input id="start" name="start" type="date" value={form.start} onChange={handleChange} className="field" />
        </div>
        <div>
          <label htmlFor="end" className="label">
            End date
          </label>
          <input id="end" name="end" type="date" value={form.end} onChange={handleChange} className="field" />
        </div>
        <div className="sm:col-span-3">
          <button type="submit" disabled={incomplete} className="btn-primary w-full sm:w-auto">
            Run backtest
          </button>
          {incomplete && <p className="mt-2 text-sm text-muted">Fill in all four fields to run a test.</p>}
        </div>
      </form>
    </div>
  )
}
