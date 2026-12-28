import { useId, type ReactNode } from "react"

export function Assumed({ note }: { note?: string }) {
  if (!note) return null
  return (
    <span className="mt-1 block text-sm text-muted">
      <span className="sample-tag mr-1.5">Assumed</span>
      {note}
    </span>
  )
}

interface FieldProps {
  label: string
  note?: string
  hint?: ReactNode
  className?: string
  children: (props: { id: string; "aria-describedby": string }) => ReactNode
}

export function Field({ label, note, hint, className, children }: FieldProps) {
  const id = useId()
  return (
    <div className={className}>
      <label htmlFor={id} className="label">
        {label}
      </label>
      {children({ id, "aria-describedby": `${id}-help` })}
      <div id={`${id}-help`}>
        {hint && <span className="mt-1 block text-sm text-muted">{hint}</span>}
        <Assumed note={note} />
      </div>
    </div>
  )
}

/** A number box where empty means "none". */
export function NumberField({
  value,
  onChange,
  step,
  ...field
}: Omit<FieldProps, "children"> & { value: number | null; onChange: (n: number | null) => void; step?: string }) {
  return (
    <Field {...field}>
      {(props) => (
        <input
          {...props}
          type="number"
          step={step ?? "any"}
          min="0"
          className="field tabular-nums"
          value={value ?? ""}
          onChange={(e) => onChange(e.target.value === "" ? null : Number(e.target.value))}
        />
      )}
    </Field>
  )
}

export function Alert({ message }: { message: string | null }) {
  return (
    <div role="alert">
      {message && <p className="rounded-control bg-[#fdecec] px-4 py-3 font-medium break-words text-loss">{message}</p>}
    </div>
  )
}
