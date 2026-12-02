import { describe, expect, it } from 'vitest'

import { registry } from '@/contrib/registry'

import { contributedRoutes, ROUTES_AREA } from '../../routes'

import { META_STUDIO_ROUTE } from './route-entry'

describe('Meta Studio route entry', () => {
  it('mounts a full page through the routes area at its own path', () => {
    const route = contributedRoutes(registry.getArea(ROUTES_AREA)).find(r => r.path === META_STUDIO_ROUTE)

    expect(route).toBeDefined()
    expect(route?.title).toBe('Meta Studio')
    expect(typeof route?.render).toBe('function')
  })

  it('uses a single-segment path no core route reserves', () => {
    expect(META_STUDIO_ROUTE).toMatch(/^\/[a-z-]+$/)
  })
})
