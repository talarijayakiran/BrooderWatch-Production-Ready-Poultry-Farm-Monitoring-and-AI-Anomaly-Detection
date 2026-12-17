import { useId } from 'react'
import type { InputHTMLAttributes } from 'react'

interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string
  helpText?: string
  error?: string
}

export function Input({ id, label, helpText, error, ...props }: InputProps) {
  const generatedId = useId()
  const inputId = id ?? generatedId
  const helpId = helpText ? `${inputId}-help` : undefined
  const errorId = error ? `${inputId}-error` : undefined
  const describedBy = [helpId, errorId].filter(Boolean).join(' ') || undefined

  return (
    <div className="input-field">
      <label className="input-field__label" htmlFor={inputId}>
        {label}
      </label>
      <input
        aria-describedby={describedBy}
        aria-invalid={error ? true : undefined}
        className="input-field__control"
        id={inputId}
        {...props}
      />
      {helpText && (
        <p className="input-field__help" id={helpId}>
          {helpText}
        </p>
      )}
      {error && (
        <p className="input-field__error" id={errorId}>
          {error}
        </p>
      )}
    </div>
  )
}
