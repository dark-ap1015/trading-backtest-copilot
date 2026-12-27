import { useEffect, useRef, useState } from "react"
import { Link, useLocation, useNavigate } from "react-router"
import HistoryPanel from "../components/HistoryPanel"
import { Logo } from "../components/Logo"
import ResultsView, { type BacktestResults } from "../components/ResultsView"
import StrategyForm, { type StrategyInput } from "../components/StrategyForm"
import { apiUrl } from "../config/api"
import { brand } from "../config/brand"
import { useDocumentTitle } from "../lib/useDocumentTitle"
import { useSession } from "../session/context"

type AppPhase = "form" | "loading" | "results"

/** The signed-in app. Phase 5 rebuilds this around prop firm results. */
export default function Workspace() {
  useDocumentTitle("App")
  const navigate = useNavigate()
  const session = useSession()
  const showExample = useLocation().state?.showExample === true
  const [appPhase, setAppPhase] = useState<AppPhase>("form")
  const [results, setResults] = useState<BacktestResults | null>(null)
  const [error, setError] = useState<string | null>(null)
  const historyRef = useRef<HTMLDialogElement>(null)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [logoutFailed, setLogoutFailed] = useState(false)

  useEffect(() => {
    if (historyOpen) historyRef.current?.showModal()
  }, [historyOpen])

  async function handleLogout() {
    setLogoutFailed(false)
    // Leave first. Otherwise the signed-out redirect sends people to the login page.
    const ended = await session.signOut(() => navigate("/", { replace: true, flushSync: true }))
    if (!ended) setLogoutFailed(true)
  }

  async function handleSubmit(formData: StrategyInput) {
    setAppPhase("loading")
    setError(null)

    try {
      const res = await fetch(apiUrl("/backtest"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify(formData),
      })

      if (!res.ok) {
        const err = await res.json()
        throw new Error(err.detail || "Backtest failed")
      }

      const data = await res.json()
      setResults({ ...data, formData })
      setAppPhase("results")
    } catch (e) {
      setError(e instanceof Error ? e.message : "Backtest failed")
      setAppPhase("form")
    }
  }

  async function handleSelectHistory(id: number) {
    setHistoryOpen(false)
    setAppPhase("loading")
    try {
      const res = await fetch(apiUrl(`/backtest/${id}`), {
        credentials: "include",
      })
      if (!res.ok) {
        throw new Error("Failed to load backtest")
      }
      const data = await res.json()
      // Backend now returns ticker/start_date/end_date directly on saved backtests
      setResults({
        ...data,
        formData: {
          strategy: "(loaded from history)",
          ticker: data.ticker,
          start: data.start_date,
          end: data.end_date,
        },
      })
      setAppPhase("results")
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load backtest")
      setAppPhase("form")
    }
  }

  function handleReset() {
    setAppPhase("form")
    setResults(null)
    setError(null)
  }

  return (
    <div className="min-h-dvh">
      <header className="sticky top-0 z-10 border-b border-line bg-surface">
        <div className="container-page flex min-h-16 flex-wrap items-center justify-between gap-x-6">
          <Link to="/app" onClick={handleReset} className="inline-flex min-h-11 items-center text-brand">
            <Logo />
          </Link>
          <div className="flex gap-5">
            <button type="button" className="nav-link" onClick={() => setHistoryOpen(true)}>
              History
            </button>
            <button type="button" className="nav-link" onClick={handleLogout}>
              Log out
            </button>
          </div>
        </div>
        {brand.inDevelopment && (
          <p className="bg-brand-tint px-5 py-2 text-center text-sm font-medium text-brand">
            In development: this still runs the original stock backtester. Prop firm rules come next.
          </p>
        )}
      </header>

      {logoutFailed && (
        <p role="alert" className="container-page mt-4 font-medium text-loss">
          You're still logged in because we couldn't reach the server. Try logging out again.
        </p>
      )}

      {historyOpen && (
        <dialog
          ref={historyRef}
          aria-labelledby="history-title"
          onClose={() => setHistoryOpen(false)}
          className="my-0 mr-0 ml-auto h-dvh max-h-none w-full max-w-sm bg-surface p-6 text-ink backdrop:bg-navy/50"
        >
          <div className="mb-4 flex items-center justify-between">
            <h2 id="history-title" className="text-[22px]">
              Backtest history
            </h2>
            <button type="button" className="nav-link" onClick={() => historyRef.current?.close()}>
              Close
            </button>
          </div>
          <HistoryPanel onSelect={handleSelectHistory} />
        </dialog>
      )}

      <main>
        {appPhase === "form" && <StrategyForm onSubmit={handleSubmit} error={error} showExample={showExample} />}
        {appPhase === "loading" && (
          <div role="status" className="container-page py-24 text-center">
            <h1 className="text-[28px]">Running your backtest</h1>
            <p className="mt-2 text-muted">This usually takes 1 to 2 minutes. Keep this page open.</p>
          </div>
        )}
        {appPhase === "results" && results && <ResultsView results={results} onReset={handleReset} />}
      </main>
    </div>
  )
}
