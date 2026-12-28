import { brand } from "../config/brand"

/** Equity climbing in steps above a flat floor line. Takes the current text colour. */
export function LogoMark({ size = 32 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden="true">
      <path d="M4 19H12V12H20V5H28" stroke="currentColor" strokeWidth="4.5" />
      <path d="M4 27H28" stroke="currentColor" strokeWidth="4.5" />
    </svg>
  )
}

export function Logo() {
  return (
    <span className="inline-flex items-center gap-2 sm:gap-2.5">
      <LogoMark size={28} />
      <span className="font-display text-lg sm:text-xl font-bold tracking-tight whitespace-nowrap">{brand.name}</span>
    </span>
  )
}
