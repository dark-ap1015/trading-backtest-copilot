import { useRef, useState, type ReactNode } from "react"

export default function Tabs({ label, tabs }: { label: string; tabs: { name: string; content: ReactNode }[] }) {
  const [active, setActive] = useState(0)
  const list = useRef<HTMLDivElement>(null)

  function onKeyDown(e: React.KeyboardEvent) {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key]
    if (!step) return
    e.preventDefault()
    const next = (active + step + tabs.length) % tabs.length
    setActive(next)
    list.current?.querySelectorAll("button")[next]?.focus()
  }

  return (
    <div>
      <div ref={list} role="tablist" aria-label={label} className="flex overflow-x-auto border-b border-line" onKeyDown={onKeyDown}>
        {tabs.map((tab, i) => (
          <button
            key={tab.name}
            type="button"
            role="tab"
            id={`tab-${i}`}
            aria-selected={i === active}
            aria-controls="tab-panel"
            tabIndex={i === active ? 0 : -1}
            className="min-h-11 border-b-3 border-transparent px-3 font-semibold whitespace-nowrap sm:px-4 text-muted aria-selected:border-brand aria-selected:text-brand"
            onClick={() => setActive(i)}
          >
            {tab.name}
          </button>
        ))}
      </div>
      <div role="tabpanel" id="tab-panel" aria-labelledby={`tab-${active}`} className="pt-4">
        {tabs[active].content}
      </div>
    </div>
  )
}
