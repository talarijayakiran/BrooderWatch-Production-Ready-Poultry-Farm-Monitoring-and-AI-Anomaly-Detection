import type { ButtonHTMLAttributes } from 'react'
import { Link } from 'react-router-dom'
import type { LinkProps } from 'react-router-dom'

export type ButtonVariant = 'primary' | 'secondary' | 'forest'
export type ButtonSize = 'small' | 'medium' | 'large'

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant
  size?: ButtonSize
}

export function Button({
  variant = 'primary',
  size = 'medium',
  className,
  type = 'button',
  ...props
}: ButtonProps) {
  const classes = ['button', `button--${variant}`, size !== 'medium' ? `button--${size}` : '', className]
    .filter(Boolean)
    .join(' ')

  return <button className={classes} type={type} {...props} />
}

interface ButtonLinkProps extends Omit<LinkProps, 'to'> {
  to: string
  variant?: ButtonVariant
  size?: ButtonSize
}

export function ButtonLink({
  to,
  variant = 'primary',
  size = 'medium',
  className,
  ...props
}: ButtonLinkProps) {
  const classes = ['button', `button--${variant}`, size !== 'medium' ? `button--${size}` : '', className]
    .filter(Boolean)
    .join(' ')

  return <Link className={classes} to={to} {...props} />
}
