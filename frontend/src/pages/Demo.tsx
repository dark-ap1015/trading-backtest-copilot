import { useState } from "react"
import { Link } from "react-router"
import { Logo } from "../components/Logo"
import SiteFooter from "../components/SiteFooter"
import openingRange from "../demo/opening-range.json"
import priorDay from "../demo/prior-day.json"
import { useDocumentTitle } from "../lib/useDocumentTitle"
import type { SavedWindows } from "../workspace/PriceChart"
import Results from "../workspace/Results"
import type { Run } from "../workspace/types"

interface Example {
  title: string
  run: Run
  charts: SavedWindows
}

// Built by `python -m backend.demo` from random prices. Nothing here comes from the server.
const EXAMPLES = [openingRange, priorDay] as unknown as Example[]

export default function Demo() {
  useDocumentTitle("Demo")
  const [chosen, setChosen] = useState(0)
  const { run, charts } = EXAMPLES[chosen]

  return (
    <>
      <header className="border-b border-line bg-surface">
        <div className="container-page flex min-h-[72px] items-center justify-between gap-3">
          <Link to="/" className="inline-flex min-h-11 items-center text-brand">
            <Logo />
          </Link>
          <Link to="/login" className="nav-link">
            Log in
          </Link>
        </div>
      </header>
      <main className="container-page py-8">
        <h1 className="text-[32px] leading-tight tracking-tight lg:text-[44px]">Example results on made-up prices</h1>
        <p className="mt-3 max-w-[65ch] rounded-control bg-brand-tint px-4 py-3 font-medium text-brand">
          Every price here is random synthetic data. These are not market results and say nothing about whether a strategy
          works.
        </p>
        <div role="group" aria-label="Choose an example" className="mt-5 flex flex-wrap gap-2">
          {EXAMPLES.map((example, i) => (
            <button
              key={example.title}
              type="button"
              aria-pressed={i === chosen}
              className={`min-h-11 rounded-control px-4 font-medium ${
                i === chosen ? "bg-brand text-white" : "bg-brand-tint text-brand hover:underline"
              }`}
              onClick={() => setChosen(i)}
            >
              {example.title}
            </button>
          ))}
        </div>

        <div className="mt-6 grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
          <aside className="space-y-3 rounded-card bg-surface p-5 text-sm shadow-card">
            <h2 className="h3">{run.spec.name}</h2>
            <p>{run.description}</p>
            <p className="text-muted">
              {run.spec.symbol} · {run.spec.bar_minutes}-minute bars · {run.spec.contracts} contract(s) · {run.profile.label}
            </p>
            <p className="text-muted">
              Firm names only describe public rules. We aren't affiliated with any prop firm. Check current rules on the
              firm's own site.
            </p>
          </aside>
          <Results key={run.spec.name} run={run} result={run.result!} demoCharts={charts} />
        </div>
      </main>
      <SiteFooter />
    </>
  )
}
