import type { HTMLAttributes } from 'react'

interface PageContainerProps extends HTMLAttributes<HTMLDivElement> {
  className?: string
}

export function PageContainer({ className, ...props }: PageContainerProps) {
  return (
    <div className={['page-container', className].filter(Boolean).join(' ')} {...props} />
  )
}
