import { useEffect, useRef } from 'react'
import type { Details } from '../../shared/types'

type Props = {
  details: Details
  onChange: (part: Partial<Details>) => void
  /** For a new AI, which needs a subject and starts with typing its name. */
  isNew?: boolean
}

/** The name, subject and description of an AI. */
export function DetailFields({ details, onChange, isNew = false }: Props) {
  return (
    <>
      <Field label="Name" value={details.name} onChange={(name) => onChange({ name })} autoFocus={isNew} required />
      <Field
        label="Subject"
        value={details.subject}
        onChange={(subject) => onChange({ subject })}
        required={isNew}
      />
      <label className="flex flex-1 flex-col gap-1.5">
        <span className="font-semibold">
          Description <span className="font-normal text-soft">(optional)</span>
        </span>
        <textarea
          rows={isNew ? 4 : 3}
          value={details.description}
          maxLength={500}
          onChange={(event) => onChange({ description: event.target.value })}
          className="well w-full flex-1 resize-y px-3.5 py-3 text-lg leading-[1.4]"
        />
      </label>
    </>
  )
}

type FieldProps = {
  label: string
  value: string
  onChange: (value: string) => void
  autoFocus?: boolean
  required?: boolean
}

function Field({ label, value, onChange, autoFocus, required }: FieldProps) {
  const element = useRef<HTMLInputElement>(null)

  // The browser's own check accepts a name that is only spaces.
  useEffect(() => {
    const isMissing = required && !value.trim()
    element.current?.setCustomValidity(isMissing ? `Enter the ${label.toLowerCase()}.` : '')
  }, [value, label, required])

  return (
    <label className="flex flex-col gap-1.5">
      <span className="font-semibold">{label}</span>
      <input
        ref={element}
        type="text"
        value={value}
        maxLength={80}
        autoFocus={autoFocus}
        onChange={(event) => onChange(event.target.value)}
        className="well h-13 w-full px-3.5 text-lg"
      />
    </label>
  )
}
