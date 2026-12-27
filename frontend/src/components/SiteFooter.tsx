import { Link } from "react-router"
import { brand } from "../config/brand"
import { Logo } from "./Logo"

export default function SiteFooter() {
  return (
    <footer className="on-navy border-t border-white/15 bg-navy py-12 text-white">
      <div className="container-page">
        <div className="flex flex-col gap-6 md:flex-row md:items-center md:justify-between">
          <Logo />
          <nav aria-label="Footer">
            <ul className="flex flex-wrap gap-x-7">
              <FooterLink to="/terms">Terms</FooterLink>
              <FooterLink to="/privacy">Privacy</FooterLink>
              <FooterLink to="/risk">Risk disclosure</FooterLink>
              {brand.supportEmail && (
                <li>
                  <a className="inline-flex min-h-11 items-center hover:underline" href={`mailto:${brand.supportEmail}`}>
                    Contact
                  </a>
                </li>
              )}
            </ul>
          </nav>
        </div>
        <p className="mt-6 max-w-[70ch] text-sm leading-relaxed text-[#c9d5e5]">
          {brand.name} is an educational tool, not financial advice. It is not affiliated with, endorsed by or
          sponsored by any prop firm. Backtested results are hypothetical, and past results do not predict future
          results.
        </p>
      </div>
    </footer>
  )
}

function FooterLink({ to, children }: { to: string; children: string }) {
  return (
    <li>
      <Link to={to} className="inline-flex min-h-11 items-center hover:underline">
        {children}
      </Link>
    </li>
  )
}
