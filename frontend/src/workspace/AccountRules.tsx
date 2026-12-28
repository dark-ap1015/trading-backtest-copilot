import { Field, NumberField } from "./fields"
import { DRAWDOWN_MODES } from "./format"
import { CUSTOM_START, summarise } from "./profile"
import type { Profile } from "./types"

interface Props {
  presets: Profile[]
  profile: Profile
  onChange: (profile: Profile) => void
}

export default function AccountRules({ presets, profile, onChange }: Props) {
  const custom = profile.id === "custom"
  const preset = presets.find((p) => p.id === profile.id)

  /** Editing any value makes the rules your own, never the firm's. */
  function edit(change: Partial<Profile>) {
    const label = custom ? profile.label : `Custom, based on ${profile.label}`
    onChange({ ...profile, ...change, id: "custom", firm: "Custom", label, verified_on: null })
  }

  const number = (key: keyof Profile, label: string, required = false, hint?: string) => (
    <NumberField
      label={label}
      hint={hint}
      value={profile[key] as number | null}
      onChange={(n) => edit({ [key]: required ? (n ?? 0) : n })}
    />
  )

  return (
    <section aria-labelledby="account-title" className="rounded-card bg-surface p-5 shadow-card sm:p-6">
      <h2 id="account-title" className="h3">
        Account rules
      </h2>
      <Field label="Evaluation" className="mt-3">
        {(props) => (
          <select
            {...props}
            className="field"
            value={profile.id}
            onChange={(e) => onChange(presets.find((p) => p.id === e.target.value) ?? CUSTOM_START)}
          >
            {presets.map((p) => (
              <option key={p.id} value={p.id}>
                {p.label}
              </option>
            ))}
            <option value="custom">{custom ? profile.label : "Custom rules"}</option>
          </select>
        )}
      </Field>
      <p className="mt-3 tabular-nums">{summarise(profile)}</p>
      {preset && !preset.verified_on && (
        <p className="mt-2 text-sm text-muted">
          <strong>Not yet checked</strong> on the firm's own site. Confirm these numbers before relying on them.
        </p>
      )}
      {preset?.verified_on && <p className="mt-2 text-sm text-muted">Checked on {preset.verified_on}.</p>}
      {profile.notes.length > 0 && (
        <ul className="mt-2 list-disc pl-5 text-sm text-muted">
          {profile.notes.filter((n) => n.startsWith("Not modelled")).map((n) => <li key={n}>{n}</li>)}
        </ul>
      )}

      <details className="mt-2">
        <summary className="flex min-h-11 items-center font-medium text-brand underline underline-offset-4">
          Edit rules
        </summary>
        <div className="grid gap-4 pt-2 sm:grid-cols-2 lg:grid-cols-3">
          {number("account_size", "Account size ($)", true)}
          {number("profit_target", "Profit target ($)", true)}
          {number("max_drawdown", "Maximum drawdown ($)", true)}
          <Field label="Drawdown type">
            {(props) => (
              <select
                {...props}
                className="field"
                value={profile.drawdown_mode}
                onChange={(e) => edit({ drawdown_mode: e.target.value as Profile["drawdown_mode"] })}
              >
                {Object.entries(DRAWDOWN_MODES).map(([value, name]) => (
                  <option key={value} value={value}>
                    {name}
                  </option>
                ))}
              </select>
            )}
          </Field>
          {number("drawdown_lock_balance", "Floor stops rising at ($)", false, "Empty means it keeps rising.")}
          {number("daily_loss_limit", "Daily loss limit ($)", false, "Empty means none.")}
          <Field label="Hitting the daily loss limit">
            {(props) => (
              <select
                {...props}
                className="field"
                value={profile.daily_loss_action}
                onChange={(e) => edit({ daily_loss_action: e.target.value as Profile["daily_loss_action"] })}
              >
                <option value="stop_for_day">Stops trading for the day</option>
                <option value="fail">Fails the account</option>
              </select>
            )}
          </Field>
          {number("consistency_pct", "Best day, % of profit at most", false, "Empty means no rule.")}
          {number("min_trading_days", "Minimum trading days", true)}
          {number("max_calendar_days", "Time limit (calendar days)", false, "Empty means none.")}
          {number("max_minis", "Most mini contracts", false, "Needed to trade ES or NQ.")}
          {number("max_micros", "Most micro contracts", false, "Needed to trade MES or MNQ.")}
          <Field label="Flat by (New York time)" hint="Empty means the end of the session.">
            {(props) => (
              <input
                {...props}
                type="time"
                className="field"
                value={profile.flat_by_et?.slice(0, 5) ?? ""}
                onChange={(e) => edit({ flat_by_et: e.target.value || null })}
              />
            )}
          </Field>
        </div>
      </details>
    </section>
  )
}
