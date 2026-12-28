import { Field, NumberField } from "./fields"
import type { Market, Spec } from "./types"

interface Props {
  spec: Spec
  markets: Market[]
  onChange: (spec: Spec) => void
}

/** Every rule we understood, editable. */
export default function RulesForm({ spec, markets, onChange }: Props) {
  const set = (change: Partial<Spec>) => onChange({ ...spec, ...change })
  const note = (field: keyof Spec) =>
    spec.assumptions.filter((a) => a.field === field).map((a) => a.text).join(" ") || undefined
  const symbols = [...new Set([spec.symbol, ...markets.map((m) => m.symbol as Spec["symbol"])])]

  const text = (field: "name" | "stop" | "target", label: string, hint?: string) => (
    <Field label={label} hint={hint} note={note(field)} className="sm:col-span-2">
      {(props) => (
        <input
          {...props}
          className="field"
          value={spec[field] ?? ""}
          onChange={(e) => set({ [field]: field === "target" ? e.target.value || null : e.target.value })}
        />
      )}
    </Field>
  )
  const time = (field: "window_start_et" | "window_end_et" | "flat_by_et", label: string) => (
    <Field label={label} note={note(field)}>
      {(props) => <input {...props} type="time" className="field" value={spec[field]} onChange={(e) => set({ [field]: e.target.value })} />}
    </Field>
  )
  const number = (field: keyof Spec, label: string, hint?: string) => (
    <NumberField
      label={label}
      hint={hint}
      note={note(field)}
      value={spec[field] as number | null}
      onChange={(n) => set({ [field]: n })}
    />
  )

  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {text("name", "Name")}
      <Field label="Market" note={note("symbol")}>
        {(props) => (
          <select {...props} className="field" value={spec.symbol} onChange={(e) => set({ symbol: e.target.value as Spec["symbol"] })}>
            {symbols.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        )}
      </Field>
      <Field label="Bar size" note={note("bar_minutes")}>
        {(props) => (
          <select {...props} className="field" value={spec.bar_minutes} onChange={(e) => set({ bar_minutes: Number(e.target.value) })}>
            {[1, 2, 3, 5, 10, 15, 30, 60].map((m) => (
              <option key={m} value={m}>
                {m} minute{m > 1 && "s"}
              </option>
            ))}
          </select>
        )}
      </Field>
      <Field label="Direction" note={note("direction")}>
        {(props) => (
          <select {...props} className="field" value={spec.direction} onChange={(e) => set({ direction: e.target.value as Spec["direction"] })}>
            <option value="both">Long and short</option>
            <option value="long">Long only</option>
            <option value="short">Short only</option>
          </select>
        )}
      </Field>
      {number("max_trades_per_day", "Most trades per day", "Empty means no limit.")}
      {time("window_start_et", "First entry (New York)")}
      {time("window_end_et", "Last entry (New York)")}
      <Field label="Entry rules (one per line)" note={note("entry_rules")} className="sm:col-span-2">
        {(props) => (
          <textarea
            {...props}
            rows={Math.max(3, spec.entry_rules.length + 1)}
            className="field"
            value={spec.entry_rules.join("\n")}
            onChange={(e) => set({ entry_rules: e.target.value.split("\n") })}
          />
        )}
      </Field>
      {text("stop", "Stop loss")}
      {text("target", "Profit target", "Empty means no target.")}
      {number("contracts", "Contracts per trade", "Fill in this or dollars at risk.")}
      {number("risk_dollars", "Dollars at risk per trade", "Fill in this or contracts.")}
      {number("breakeven_after_points", "Move stop to entry after (points)")}
      {number("breakeven_after_r", "Or after (times the first risk)")}
      {number("trail_points", "Trail the stop by (points)")}
      {number("trail_after_points", "Start trailing after (points)")}
      {time("flat_by_et", "Close all positions by (New York)")}
    </div>
  )
}
