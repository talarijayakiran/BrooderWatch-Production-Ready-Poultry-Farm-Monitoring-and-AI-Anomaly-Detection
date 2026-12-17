# Phase 06B — Frontend Foundation

## Status

Phase 06B implements the design-system and navigation foundation only. It does not implement operational dashboard data, sign-in, observation browsing, analytics, investigations UI, incidents, notifications, or deployment.

The existing Phase 06A report remains unchanged. The backend remains unchanged.

## Implemented structure

```text
frontend/src/
  app/
    AppRouter.tsx
  components/
    Brand.tsx
    feedback/StatePanel.tsx
    icons/Icon.tsx
    ui/
      Badge.tsx
      Button.tsx
      Card.tsx
      IconButton.tsx
      Input.tsx
      SectionHeading.tsx
      StatusIndicator.tsx
  features/
    welcome/
      WelcomePage.tsx
      welcome.css
  layout/
    AppShell.tsx
    PageContainer.tsx
    Sidebar.tsx
    Topbar.tsx
  lib/api/
    client.ts
    config.ts
    types.ts
  App.tsx
  App.css
  index.css
frontend/public/brooderwatch.svg
```

`frontend/index.html` now has BrooderWatch page metadata and the custom product favicon. Existing Vite starter assets remain in the project but are no longer used by the app.

## Design tokens and visual system

The global CSS custom properties use the approved colors:

| Token | Value |
|---|---|
| Forest Green | `#173D35` |
| Warm Ivory | `#F5F4EC` |
| Teal | `#218C83` |
| Harvest Amber | `#E2A33B` |
| Signal Red | `#B94B45` |
| Mist Neutral | `#E8ECE8` |

The implementation adds spacing/container and radius/shadow tokens, system-font typography, restrained surfaces, and visible focus rings. Primary buttons use a darker teal shade for readable white-on-teal contrast while the exact teal token remains available for interactive accents. No remote font or image request is used.

## Reusable components

- `Button` and `ButtonLink`: typed button variants and internal route links.
- `Card`, `Badge`, `Input`, `IconButton`, `SectionHeading`, and `StatusIndicator`.
- `EmptyState`, `ErrorState`, `LoadingState`, and `UnavailableState`.
- `Brand` and an inline SVG `Icon` set avoid adding an icon dependency.
- `PageContainer`, `Sidebar`, `Topbar`, and `AppShell` form the reusable application layout.

Controls use semantic elements and accessible labels; focus styles, live feedback roles, skip links, and reduced-motion handling are included. Disabled notification controls are explicitly labelled unavailable and show no invented count.

## Welcome experience

The landing page presents the product purpose, Monitor → Detect → Investigate → Respond workflow, current capability status, and trust limitations. A locally rendered SVG poultry-house illustration is labelled as illustrative and explicitly says it is not live sensor data.

Copy distinguishes backend-supported pieces from experimental or not-yet-built functionality. It does not show operational metrics, claim real-farm model validation, invent a risk score, claim sensors, or imply diagnosis, incident delivery, or equipment control.

## Routes

React Router 7 is configured:

| Route | Behavior |
|---|---|
| `/` | Welcome page with in-page navigation and CTAs |
| `/sign-in` | Clearly unavailable authentication placeholder; no form or credential collection |
| `/app` | Redirects to `/app/overview` |
| `/app/overview` | Honest overview placeholder |
| `/app/monitoring` | Honest monitoring placeholder |
| `/app/analytics` | Honest analytics placeholder |
| `/app/investigations` | Honest investigation/response placeholder |
| `*` | Useful not-found state |

The application shell has the proposed navigation, mobile drawer, page title, “No farm selected” context, explicit “Preview · not signed in” status, and a disabled notification placeholder. There are no authentication guards because no backend authentication exists.

## API-client foundation

`lib/api/config.ts` centralizes `VITE_API_BASE_URL`; its default is the relative `/api/v1` prefix used by the current FastAPI routes. `lib/api/client.ts` provides a generic typed `fetch` helper, a 30-second default timeout, caller-abort support, an `ApiError` type, and fixed safe error messages by HTTP status. It does not parse or expose raw error bodies.

`types.ts` begins with the actual health-response shape. No API endpoint is invoked by the Phase 06B pages. No Gemini key, API credential, or secret is present in frontend configuration.

The relative base assumes same-origin API routing. The repository has no Vite proxy or configured backend origin, so the local browser-to-backend connection remains unconfigured; Phase 06C must set `VITE_API_BASE_URL` to the approved API origin or add an explicit development proxy and matching backend CORS policy. This report does not guess a backend host or port.

## Dependency decisions

- Added `react-router-dom` **7.18.8** to the frontend dependency manifest and lockfile because route boundaries and navigation are explicit Phase 06B acceptance requirements.
- No Tailwind, chart, icon, state-management, or test-framework dependency was added. Token-based CSS and inline SVGs are sufficient for this phase; charts are not useful until an observation-history/aggregation API exists.
- The frontend manifest's existing React, Vite, TypeScript, and Oxlint versions were not upgraded.

## Responsive and accessibility behavior

The landing navigation collapses to a labelled mobile menu; the application shell uses a mobile sidebar drawer with a close scrim and Escape handling. Internal links navigate to actual sections/routes. Responsive styles cover small mobile through desktop widths. The interface includes skip links, semantic `main`/`nav`/`header` structures, accessible icon-button names, meaningful illustration text, keyboard focus rings, and `prefers-reduced-motion` handling.

## Verification performed

Commands were run from `E:\BrooderWatch\frontend`:

| Command | Actual result |
|---|---|
| `npm install react-router-dom` (with frontend as npm prefix) | Completed; 4 packages added; npm reported 0 vulnerabilities. |
| `npm ls react-router-dom --depth=0` | `frontend@0.0.0` → `react-router-dom@7.18.8`. |
| `npm run build` | Passed: `tsc -b` succeeded; Vite 8.4.4 built 40 modules. |
| `npm run lint` | Passed: Oxlint returned exit code 0 with no diagnostics. |
| Frontend unit tests | No frontend test script or frontend test suite exists; none was claimed or run. |

Browser-driven checks on the local Vite server:

- Confirmed welcome headline/navigation, sign-in unavailable page, all four application placeholders, not-found page, and `/app` redirect.
- Confirmed mobile menu opens and navigation closes it; an Escape key event closes the app drawer.
- Checked landing and shell at widths 320, 360, 375, 760, 768, 980, and 1440 CSS pixels; `scrollWidth` did not exceed the viewport after the narrow-shell correction.
- Confirmed sign-in placeholder has zero inputs and states no credentials were collected.
- Captured no page errors or browser console errors during route checks.
- These are browser automation checks, not a screen-reader, physical-device, or human accessibility review.

### Package-install recovery note

The first `npm install react-router-dom` invocation was accidentally run at the repository root. That install was immediately uninstalled; the generated empty root `package.json`, `package-lock.json`, and the empty npm lock artifact were removed. The final package and lock changes are under `frontend/` only, and the final root-level npm artifacts are absent.

## Remaining issues and Phase 06C readiness

- **Authentication is unavailable:** Phase 07 must provide real authentication and authorization before sign-in or protected-page claims.
- **No farm data APIs are integrated:** current backend lacks observation read/history, farm summary, and trends. Phase 06C must use only endpoints confirmed by source and must request/approve any needed API additions separately.
- **API origin is not configured for local Vite:** decide a safe proxy or explicit origin/CORS arrangement before the first browser API integration.
- No frontend test framework is present; add focused tests only when the next implementation work justifies it.

**Phase 06C readiness: PARTIALLY READY.** The app shell, navigation, visual tokens, placeholders, and typed API boundary are ready to build on. CSV upload/result integration can be added against existing backend routes, but imported observation browsing and dashboard metrics remain blocked by missing read APIs. Do not start Phase 06C until explicitly approved.
