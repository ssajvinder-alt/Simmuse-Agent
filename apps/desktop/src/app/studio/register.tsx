import { type ComponentType, lazy, type LazyExoticComponent, Suspense } from 'react'
import { useNavigate } from 'react-router'

import { PALETTE_AREA, type PaletteContribution } from '@/app/command-palette/contrib'
import { ContribBoundary } from '@/contrib/react/boundary'
import { registry } from '@/contrib/registry'
import { translateNow } from '@/i18n'
import { requestRoute } from '@/store/recovery-requests'

import { NEW_CHAT_ROUTE, type RouteContribution, ROUTES_AREA } from '../routes'

import { STUDIO_PAGES, type StudioPage } from './pages'
import { StudioPlaceholder } from './placeholder'

// One lazy component per entry, created once: a fresh `lazy()` per render would
// re-suspend on every parent update.
const LAZY = new Map<string, LazyExoticComponent<ComponentType>>()

function lazyPage(page: StudioPage): LazyExoticComponent<ComponentType> | null {
  if (!page.load) {
    return null
  }

  let component = LAZY.get(page.id)

  if (!component) {
    component = lazy(page.load)
    LAZY.set(page.id, component)
  }

  return component
}

function StudioRoute({ page }: { page: StudioPage }) {
  const navigate = useNavigate()
  const Page = lazyPage(page)

  if (!Page) {
    return <StudioPlaceholder onBack={() => navigate(NEW_CHAT_ROUTE)} page={page} />
  }

  return (
    <ContribBoundary id={page.path}>
      <Suspense fallback={null}>
        <Page />
      </Suspense>
    </ContribBoundary>
  )
}

/** Register every Studio page into the `routes` area and the ⌘K palette, in one
 *  batch so each area notifies once. Idempotent: same ids replace in place. */
export function registerStudio(pages: readonly StudioPage[] = STUDIO_PAGES): () => void {
  return registry.registerMany(
    pages
      .filter(page => !page.owned)
      .flatMap((page, index) => {
        const title = translateNow(`studio.pages.${page.id}.title`)

        return [
          {
            id: `studio.${page.id}`,
            area: ROUTES_AREA,
            order: index,
            title,
            data: { path: page.path } satisfies RouteContribution,
            render: () => <StudioRoute page={page} />
          },
          {
            id: `studio.${page.id}.palette`,
            area: PALETTE_AREA,
            order: index,
            data: {
              id: `studio.${page.id}`,
              label: `Studio: ${title}`,
              keywords: ['studio', title.toLowerCase()],
              run: () => requestRoute(page.path)
            } satisfies PaletteContribution
          }
        ]
      })
  )
}
