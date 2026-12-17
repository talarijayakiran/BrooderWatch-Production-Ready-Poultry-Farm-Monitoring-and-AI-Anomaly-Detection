import { Link } from 'react-router-dom'

interface BrandProps {
  className?: string
}

export function Brand({ className }: BrandProps) {
  return (
    <Link aria-label="BrooderWatch home" className={`brand ${className ?? ''}`} to="/">
      <span aria-hidden="true" className="brand__mark">
        <svg fill="none" height="25" viewBox="0 0 28 28" width="25">
          <path
            d="M6 17.6c0-4.1 3.2-7.4 7.2-7.4 2.3 0 4.4 1.1 5.7 2.9l3.2.5-2.6 2.1c-.2 4.2-3.1 7.1-7.5 7.1H6v-5.2Z"
            fill="currentColor"
            opacity=".94"
          />
          <path d="M18.5 12.2 21 9l2.6 3.6-4.5-.4Z" fill="#E2A33B" />
          <circle cx="15.3" cy="13.3" r="1" fill="#173D35" />
          <path d="M8 21.3c1.2-1.8 2.8-2.7 5-2.7" stroke="#218C83" strokeLinecap="round" strokeWidth="1.5" />
        </svg>
      </span>
      <span>
        <span className="brand__name">BrooderWatch</span>
        <span className="brand__descriptor">Farm insight, grounded</span>
      </span>
    </Link>
  )
}
