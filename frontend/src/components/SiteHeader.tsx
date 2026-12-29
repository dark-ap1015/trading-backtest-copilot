import { useState } from "react"
import { Link } from "react-router"
import { useSignups } from "../lib/useSignups"
import { useSession } from "../session/context"
import { Logo } from "./Logo"

const SECTIONS = [
  { href: "#how-it-works", label: "How it works" },
  { href: "#pass-rate", label: "Pass rate" },
  { href: "#faq", label: "FAQ" },
]

export default function SiteHeader() {
  const [open, setOpen] = useState(false)
  const signedIn = useSession().status === "signedIn"
  const { signups } = useSignups()
  const main = {
    open: { to: "/signup", label: "Get started" },
    waitlist: { to: "/signup", label: "Join the waitlist" },
    closed: { to: "/demo", label: "See the demo" },
  }[signups]

  return (
    <header
      className="sticky top-0 z-20 border-b border-line bg-surface"
      onKeyDown={(e) => e.key === "Escape" && setOpen(false)}
    >
      <div className="container-page flex min-h-[72px] items-center justify-between gap-2 sm:gap-3">
        <Link to="/" className="inline-flex min-h-11 items-center text-brand">
          <Logo />
        </Link>

        <nav aria-label="Sections" className="hidden gap-7 lg:flex">
          {SECTIONS.map((s) => (
            <a key={s.href} href={s.href} className="nav-link">
              {s.label}
            </a>
          ))}
        </nav>

        <div className="flex items-center gap-1 sm:gap-2 lg:gap-6">
          {signedIn ? (
            <Link to="/app" className="btn-primary px-4 sm:px-6">
              Open app
            </Link>
          ) : (
            <>
              <Link to="/login" className="nav-link hidden lg:inline-flex">
                Log in
              </Link>
              <Link to={main.to} className="btn-primary px-3 text-sm whitespace-nowrap sm:px-6 sm:text-base">
                {main.label}
              </Link>
            </>
          )}
          <button
            type="button"
            className="-mr-2 inline-flex size-11 items-center justify-center text-ink sm:mr-0 lg:hidden"
            aria-expanded={open}
            aria-controls="mobile-menu"
            aria-label={open ? "Close menu" : "Open menu"}
            onClick={() => setOpen(!open)}
          >
            <svg width="24" height="24" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden="true">
              <path d={open ? "M5 5l14 14M19 5L5 19" : "M3 6h18M3 12h18M3 18h18"} />
            </svg>
          </button>
        </div>
      </div>

      {open && (
        <nav id="mobile-menu" aria-label="Menu" className="container-page border-t border-line py-3 lg:hidden">
          <ul>
            {SECTIONS.map((s) => (
              <li key={s.href}>
                <a href={s.href} className="nav-link w-full" onClick={() => setOpen(false)}>
                  {s.label}
                </a>
              </li>
            ))}
            {!signedIn && (
              <li>
                <Link to="/login" className="nav-link w-full">
                  Log in
                </Link>
              </li>
            )}
          </ul>
        </nav>
      )}
    </header>
  )
}
