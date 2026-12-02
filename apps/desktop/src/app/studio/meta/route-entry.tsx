/**
 * META STUDIO ROUTE ENTRY: the single place this feature touches the shell.
 *
 * Registers the full page at `META_STUDIO_ROUTE` through the existing `routes` contribution area
 * (the same door contributed pages like Kanban use), so no change to `routes.ts` is needed. The
 * Studio sidebar section links to `META_STUDIO_ROUTE`. Loaded by one side-effect import in `main.tsx`.
 */

import { lazy, Suspense } from 'react'

import { PageLoader } from '@/components/page-loader'
import { registry } from '@/contrib/registry'

import { type RouteContribution, ROUTES_AREA } from '../../routes'

export const META_STUDIO_ROUTE = '/meta-studio'

const MetaStudioPage = lazy(async () => ({ default: (await import('./index')).MetaStudioPage }))

export const META_STUDIO_CONTRIBUTION = {
  id: 'meta-studio:page',
  area: ROUTES_AREA,
  title: 'Meta Studio',
  data: { path: META_STUDIO_ROUTE } satisfies RouteContribution,
  render: () => (
    <Suspense fallback={<PageLoader />}>
      <MetaStudioPage />
    </Suspense>
  )
}

registry.register(META_STUDIO_CONTRIBUTION)
