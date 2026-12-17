import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Brand } from '../../components/Brand'
import { Icon } from '../../components/icons/Icon'
import { Badge } from '../../components/ui/Badge'
import { ButtonLink } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { IconButton } from '../../components/ui/IconButton'
import { SectionHeading } from '../../components/ui/SectionHeading'
import './welcome.css'

const workflow = [
  {
    number: '01',
    title: 'Monitor',
    icon: 'activity',
    description: 'Start with observation records and CSV validation; record browsing is still in development.',
  },
  {
    number: '02',
    title: 'Detect',
    icon: 'chart',
    description: 'Explore experimental Isolation Forest predictions when processed observations are available.',
  },
  {
    number: '03',
    title: 'Investigate',
    icon: 'sparkles',
    description: 'The backend accepts supplied evidence for a restricted investigation; its UI is coming later.',
  },
  {
    number: '04',
    title: 'Respond',
    icon: 'clipboard',
    description: 'Support operator verification; no automated controls or incident workflow are enabled.',
  },
] as const

const capabilities = [
  {
    title: 'Observation imports',
    detail: 'CSV upload and validation are available in the backend. Browsing imported records is not yet available.',
    status: 'Backend available',
    tone: 'teal',
    icon: 'upload',
  },
  {
    title: 'Environmental and flock records',
    detail: 'The observation contract includes indoor conditions, flock counts, activity, resources, and outdoor weather fields.',
    status: 'Data contract',
    tone: 'neutral',
    icon: 'farm',
  },
  {
    title: 'Anomaly signals',
    detail: 'The Isolation Forest is experimental and evaluated with synthetic data; its score is not a probability.',
    status: 'Experimental',
    tone: 'amber',
    icon: 'chart',
  },
  {
    title: 'Evidence-grounded investigation',
    detail: 'A constrained Gemini API is implemented for user-supplied observations; results are not saved as history.',
    status: 'Backend available',
    tone: 'teal',
    icon: 'sparkles',
  },
  {
    title: 'Farm dashboards and history',
    detail: 'Observation browsing, freshness, time filters, and trend aggregation need additional API support.',
    status: 'In development',
    tone: 'neutral',
    icon: 'activity',
  },
  {
    title: 'Incidents and alerts',
    detail: 'Incident lifecycle, acknowledgement, and notification delivery are planned for a later phase.',
    status: 'Not available',
    tone: 'neutral',
    icon: 'bell',
  },
] as const

function PoultryHouseIllustration() {
  return (
    <svg
      aria-label="Illustration of a poultry house in a green landscape; it does not represent live sensor readings"
      className="poultry-house"
      fill="none"
      role="img"
      viewBox="0 0 640 360"
    >
      <path d="M56 178 319 43l267 135v126H56V178Z" fill="#F5F1E4" />
      <path d="M56 178 319 43l267 135H56Z" fill="#355B48" />
      <path d="m93 174 226-112 228 112H93Z" fill="#496F58" />
      <path d="M88 180h465v116H88z" fill="#E8E4D4" />
      <path d="M88 180h465v19H88z" fill="#D9D5C6" />
      <path d="M124 216h72v80h-72zM228 216h72v80h-72zM332 216h72v80h-72zM436 216h72v80h-72z" fill="#B8D5C4" />
      <path d="M124 216h72v12h-72zM228 216h72v12h-72zM332 216h72v12h-72zM436 216h72v12h-72z" fill="#6F9B7C" />
      <path d="M160 216v80M264 216v80M368 216v80M472 216v80" stroke="#F5F1E4" strokeWidth="5" />
      <path d="M112 296h420v13H112z" fill="#D0CBB9" />
      <path d="M88 309h465v12H88z" fill="#416849" />
      <path d="M50 326c54-21 94-23 142-11 38 10 69 11 109 1 43-11 77-11 115 0 40 11 78 10 126-4 40-12 64-9 98 0v48H50v-34Z" fill="#779478" />
      <path d="M88 318c2-15 5-23 10-29M96 319c5-14 11-21 18-25M535 320c-1-16-5-23-10-29M529 321c-5-14-10-21-17-25" stroke="#527A58" strokeLinecap="round" strokeWidth="6" />
      <g fill="#F3E9D1">
        <ellipse cx="227" cy="320" rx="8" ry="5" />
        <ellipse cx="247" cy="324" rx="8" ry="5" />
        <ellipse cx="270" cy="318" rx="8" ry="5" />
      </g>
      <g fill="#D6A94C">
        <path d="M214 305c0-6 4-10 10-10 5 0 9 4 9 10 0 3-2 6-5 8h-9c-3-2-5-5-5-8Z" />
        <path d="M258 306c0-6 4-10 10-10 5 0 9 4 9 10 0 3-2 6-5 8h-9c-3-2-5-5-5-8Z" />
      </g>
      <g fill="#173D35">
        <circle cx="221" cy="304" r="1.3" />
        <circle cx="265" cy="305" r="1.3" />
      </g>
      <path d="M219 321v7m9-7v7m35-7v7m9-7v7" stroke="#A27431" strokeLinecap="round" strokeWidth="2" />
    </svg>
  )
}

function SiteHeader() {
  const [menuOpen, setMenuOpen] = useState(false)

  useEffect(() => {
    if (!menuOpen) {
      return
    }

    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setMenuOpen(false)
      }
    }

    window.addEventListener('keydown', closeOnEscape)
    return () => window.removeEventListener('keydown', closeOnEscape)
  }, [menuOpen])

  function closeMenu() {
    setMenuOpen(false)
  }

  return (
    <header className="site-header">
      <div className="site-header__inner">
        <Brand />
        <IconButton
          aria-controls="welcome-navigation"
          aria-expanded={menuOpen}
          className="mobile-menu-button"
          label={menuOpen ? 'Close site navigation' : 'Open site navigation'}
          onClick={() => setMenuOpen((open) => !open)}
        >
          <Icon name={menuOpen ? 'close' : 'menu'} size={20} />
        </IconButton>
        <nav
          aria-label="Main navigation"
          className={`site-nav${menuOpen ? ' site-nav--open' : ''}`}
          id="welcome-navigation"
        >
          <a href="#product" onClick={closeMenu}>Product</a>
          <a href="#workflow" onClick={closeMenu}>How it works</a>
          <a href="#capabilities" onClick={closeMenu}>Capabilities</a>
          <ButtonLink className="site-nav__sign-in" onClick={closeMenu} size="small" to="/sign-in" variant="secondary">
            Sign in
          </ButtonLink>
        </nav>
      </div>
    </header>
  )
}

function WorkflowSection() {
  return (
    <section aria-labelledby="workflow-title" className="workflow-section" id="workflow">
      <div className="welcome-container">
        <SectionHeading
          description="A clear path from observation to informed, farm-side verification."
          eyebrow="A practical workflow"
          id="workflow-title"
          title="Four steps. One clearer picture."
        />
        <div className="workflow-grid">
          {workflow.map((step) => (
            <Card className="workflow-card" key={step.number}>
              <div className="workflow-card__top">
                <span className="workflow-card__icon">
                  <Icon name={step.icon} size={22} />
                </span>
                <span className="workflow-card__number">{step.number}</span>
              </div>
              <h3>{step.title}</h3>
              <p>{step.description}</p>
            </Card>
          ))}
        </div>
      </div>
    </section>
  )
}

function CapabilitiesSection() {
  return (
    <section aria-labelledby="capabilities-title" className="capabilities-section" id="capabilities">
      <div className="welcome-container">
        <SectionHeading
          description="A transparent view of what the current system supports—and what is still being built."
          eyebrow="Built with care"
          id="capabilities-title"
          title="Useful signals, honest boundaries."
        />
        <div className="capabilities-grid">
          {capabilities.map((capability) => (
            <Card className="capability-card" key={capability.title}>
              <div className="capability-card__meta">
                <span className="capability-card__icon">
                  <Icon name={capability.icon} size={21} />
                </span>
                <Badge tone={capability.tone}>{capability.status}</Badge>
              </div>
              <h3>{capability.title}</h3>
              <p>{capability.detail}</p>
            </Card>
          ))}
        </div>
      </div>
    </section>
  )
}

function TrustSection() {
  return (
    <section aria-labelledby="trust-title" className="trust-section" id="product">
      <div className="welcome-container">
        <SectionHeading
          description="BrooderWatch supports farm teams with decision support—not diagnosis or automated control."
          eyebrow="Trust and transparency"
          id="trust-title"
          title="Evidence first. People in control."
        />
        <div className="trust-grid">
          <article className="trust-item">
            <h3>Know where data comes from</h3>
            <p>Demonstrations may use synthetic data. Imported or user-supplied records need source verification before interpretation.</p>
          </article>
          <article className="trust-item">
            <h3>Keep outdoor and indoor distinct</h3>
            <p>Outdoor weather fields are not shed sensor readings. No physical sensor deployment is represented here.</p>
          </article>
          <article className="trust-item">
            <h3>AI offers hypotheses, not diagnoses</h3>
            <p>Generated explanations need farm-side verification. Risk thresholds are not configured, and the system does not prescribe treatment.</p>
          </article>
        </div>
      </div>
    </section>
  )
}

export function WelcomePage() {
  return (
    <div className="welcome-page">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <SiteHeader />
      <main id="main-content">
        <section aria-labelledby="hero-title" className="hero-section">
          <div className="welcome-container hero-grid">
            <div className="hero-copy">
              <p className="eyebrow">Farm monitoring · early warning · evidence</p>
              <h1 id="hero-title">
                Every warning matters. <span>Every observation tells a story.</span>
              </h1>
              <p className="hero-copy__body">
                Connect farm conditions. Detect unusual patterns. Investigate before problems escalate.
              </p>
              <div className="hero-actions">
                <ButtonLink size="large" to="/app/overview" variant="primary">
                  Explore BrooderWatch
                  <Icon name="arrow-right" size={18} />
                </ButtonLink>
                <a className="button button--secondary button--large" href="#workflow">
                  How it works
                </a>
              </div>
              <p className="hero-note">
                <Icon name="shield" size={17} />
                Decision support for farm teams. No diagnosis or automated equipment control.
              </p>
            </div>
            <div className="hero-visual">
              <span aria-hidden="true" className="visual-sun" />
              <span aria-hidden="true" className="visual-cloud" />
              <PoultryHouseIllustration />
              <div className="visual-caption">
                <span>Illustrative farm environment</span>
                <span>No live sensor data</span>
              </div>
            </div>
          </div>
        </section>
        <WorkflowSection />
        <CapabilitiesSection />
        <TrustSection />
      </main>
      <footer className="site-footer">
        <div className="welcome-container site-footer__inner">
          <Brand />
          <nav aria-label="Footer navigation" className="site-footer__nav">
            <a href="#workflow">How it works</a>
            <a href="#capabilities">Capabilities</a>
            <Link to="/sign-in">Sign in</Link>
          </nav>
          <p className="site-footer__copy">
            © 2026 BrooderWatch · Product preview
            <br />
            No certification or real-farm validation is implied.
          </p>
        </div>
      </footer>
    </div>
  )
}
