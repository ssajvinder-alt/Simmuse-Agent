import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it } from 'vitest'

import { PALETTE_AREA } from '@/app/command-palette/contrib'
import { ContribRender } from '@/contrib/react/boundary'
import { registry } from '@/contrib/registry'

import { appViewForPath, contributedRoutes, isWorkspacePageRoute, ROUTES_AREA, routeSessionId } from '../routes'

import { STUDIO_PAGES } from './pages'
import { registerStudio } from './register'

let dispose: () => void

beforeEach(() => {
  dispose = registerStudio()
})

afterEach(() => {
  cleanup()
  dispose()
})

it('exposes the four Studio pages through the shared route registry', () => {
  const paths = contributedRoutes().map(route => route.path)

  expect(STUDIO_PAGES.map(page => page.id)).toEqual(['youtube', 'meta', 'whatsapp', 'voiceAgents'])

  for (const page of STUDIO_PAGES) {
    expect(paths).toContain(page.path)
    // A Studio path is a workspace page, never mistaken for a session id.
    expect(appViewForPath(page.path)).toBe('extension')
    expect(isWorkspacePageRoute(page.path)).toBe(true)
    expect(routeSessionId(page.path)).toBeNull()
  }
})

it('adds a palette row per page', () => {
  expect(registry.getArea(PALETTE_AREA).filter(c => c.id.startsWith('studio.'))).toHaveLength(STUDIO_PAGES.length)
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
  const again = registerStudio()
  const count = registry.getArea(ROUTES_AREA).filter(c => c.id.startsWith('studio.')).length

  again()

  expect(count).toBe(STUDIO_PAGES.length)
})
