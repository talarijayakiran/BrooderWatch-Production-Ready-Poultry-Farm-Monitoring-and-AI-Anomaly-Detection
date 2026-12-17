import type { ButtonHTMLAttributes, ReactNode } from 'react'

interface IconButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  label: string
  children: ReactNode
}

export function IconButton({ label, className, type = 'button', children, ...props }: IconButtonProps) {
  return (
    <button
      aria-label={label}
      className={['icon-button', className].filter(Boolean).join(' ')}
      type={type}
      {...props}
    >
      {children}
    </button>
  )
}
