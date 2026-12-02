import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it } from 'vitest'

import { PALETTE_AREA } from '@/app/command-palette/contrib'
import { ContribRender } from '@/contrib/react/boundary'
import { registry } from '@/contrib/registry'

import { appViewForPath, contributedRoutes, isWorkspacePageRoute, ROUTES_AREA, routeSessionId } from '../routes'

import { STUDIO_PAGES, type StudioPage } from './pages'
import { registerStudio } from './register'

let dispose: () => void

// Every shipped page owns its route, so registration is exercised with placeholder entries.
const PLACEHOLDERS: StudioPage[] = [
  { id: 'youtube', path: '/studio-youtube', codicon: 'play-circle' },
  { id: 'meta', path: '/studio-meta', codicon: 'globe' },
  { id: 'whatsapp', path: '/studio-whatsapp', codicon: 'comment-discussion' },
  { id: 'voiceAgents', path: '/studio-voice-agents', codicon: 'mic' }
]

beforeEach(() => {
  dispose = registerStudio(PLACEHOLDERS)
})

afterEach(() => {
  cleanup()
  dispose()
})

it('exposes the four Studio pages through the shared route registry', () => {
  const paths = contributedRoutes().map(route => route.path)

  expect(STUDIO_PAGES.map(page => page.id)).toEqual(['youtube', 'meta', 'whatsapp', 'voiceAgents'])

  for (const page of PLACEHOLDERS) {
    expect(paths).toContain(page.path)
    // A Studio path is a workspace page, never mistaken for a session id.
    expect(appViewForPath(page.path)).toBe('extension')
    expect(isWorkspacePageRoute(page.path)).toBe(true)
    expect(routeSessionId(page.path)).toBeNull()
  }
})

it('adds a palette row per page', () => {
  expect(registry.getArea(PALETTE_AREA).filter(c => c.id.startsWith('studio.'))).toHaveLength(PLACEHOLDERS.length)
})

it('renders the tasteful placeholder for a page without a feature loader', () => {
  const route = registry.getArea(ROUTES_AREA).find(c => c.id === 'studio.youtube')

  render(
    <MemoryRouter>
      <ContribRender render={route!.render!} />
    </MemoryRouter>
  )

  expect(screen.getByRole('heading', { name: 'YouTube is on its way' })).toBeTruthy()
  expect(screen.getByText('Coming soon')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Back to chat' })).toBeTruthy()
})

it('is idempotent: re-registering replaces entries in place', () => {
  const again = registerStudio(PLACEHOLDERS)
  const count = registry.getArea(ROUTES_AREA).filter(c => c.id.startsWith('studio.')).length

  again()

  expect(count).toBe(PLACEHOLDERS.length)
})
