import { useEffect, useRef, useState } from "react"
import { Link, Route, Routes, useLocation, useNavigate } from "react-router"
import { Logo } from "../components/Logo"
import { brand } from "../config/brand"
import { useDocumentTitle } from "../lib/useDocumentTitle"
import { useSession } from "../session/context"
import Account from "../workspace/Account"
import { useLoad } from "../workspace/api"
import Builder from "../workspace/Builder"
import Compare from "../workspace/Compare"
import { Alert } from "../workspace/fields"
import History from "../workspace/History"
import Legacy from "../workspace/Legacy"
import RunPage from "../workspace/RunPage"
import Waitlisted from "../workspace/Waitlisted"

/** The signed-in app. */
export default function Workspace() {
  useDocumentTitle("App")
  const navigate = useNavigate()
  const session = useSession()
  const location = useLocation()
  const historyRef = useRef<HTMLDialogElement>(null)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [logoutFailed, setLogoutFailed] = useState(false)
  // Asked each time the app is opened, so an approval shows on the next visit. The server enforces it too.
  const { data: me, error: meError } = useLoad<{ approved: boolean; email_updates: boolean; signups: string }>("/auth/me")
  const waiting = me?.approved === false

  useEffect(() => {
    if (historyOpen) historyRef.current?.showModal()
  }, [historyOpen])

  async function handleLogout() {
    setLogoutFailed(false)
    // Leave first. Otherwise the signed-out redirect sends people to the login page.
    const ended = await session.signOut(() => navigate("/", { replace: true, flushSync: true }))
    if (!ended) setLogoutFailed(true)
  }

  return (
    <div className="min-h-dvh">
      <header className="sticky top-0 z-10 border-b border-line bg-surface">
        <div className="container-page flex min-h-16 flex-wrap items-center justify-between gap-x-6">
          <Link to="/app" className="inline-flex min-h-11 items-center text-brand">
            <Logo />
          </Link>
          <div className="flex gap-5">
            {!waiting && (
              <>
                <Link to="/app" className="nav-link">
                  New test
                </Link>
                <button type="button" className="nav-link" onClick={() => setHistoryOpen(true)}>
                  History
                </button>
              </>
            )}
            <Link to="/app/account" className="nav-link">
              Account
            </Link>
            <button type="button" className="nav-link" onClick={handleLogout}>
              Log out
            </button>
          </div>
        </div>
        {brand.inDevelopment && (
          <p className="bg-brand-tint px-5 py-2 text-center text-sm font-medium text-brand">
            In development. Firm rules change, so confirm them with your firm.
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
              Your tests
            </h2>
            <button type="button" className="nav-link" onClick={() => historyRef.current?.close()}>
              Close
            </button>
          </div>
          <History onOpen={() => historyRef.current?.close()} />
        </dialog>
      )}

      <main>
        <Routes>
          <Route path="account" element={<Account />} />
          {me && !waiting ? (
            <>
              {/* A new key each visit, so "New test" and "retest" start from a fresh form. */}
              <Route index element={<Builder key={location.key} />} />
              <Route path="runs/:id" element={<RunPage />} />
              <Route path="compare" element={<Compare />} />
              <Route path="legacy/:id" element={<Legacy />} />
            </>
          ) : (
            <Route
              path="*"
              element={
                waiting ? (
                  <Waitlisted emailUpdates={me.email_updates} closed={me.signups === "closed"} />
                ) : meError ? (
                  <div className="container-page py-16">
                    <Alert message={meError} />
                  </div>
                ) : (
                  <p role="status" className="container-page py-16 text-muted">
                    Loading...
                  </p>
                )
              }
            />
          )}
        </Routes>
      </main>
    </div>
  )
}
