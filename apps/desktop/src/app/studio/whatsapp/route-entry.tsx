/**
 * >>> WhatsApp Studio route entry — the ONLY wiring for app/studio/whatsapp. <<<
 *
 * Registers the page as a workspace route and a command-palette row. It owns no sidebar chrome:
 * the Studio sidebar section links to WHATSAPP_STUDIO_ROUTE. The page talks to the opt-in
 * `whatsapp-marketing` backend plugin and shows a recovery message when that plugin is off.
 */

import { lazy, Suspense } from 'react'

import { PALETTE_AREA, type PaletteContribution } from '@/app/command-palette/contrib'
import { PageLoader } from '@/components/page-loader'
import { registry } from '@/contrib/registry'

import { type RouteContribution, ROUTES_AREA, syncWorkspaceRoute } from '../../routes'

export const WHATSAPP_STUDIO_ROUTE = '/studio/whatsapp'

const WhatsAppStudioPage = lazy(async () => ({ default: (await import('./index')).WhatsAppStudioPage }))

registry.registerMany([
  {
    id: 'whatsapp-studio',
    area: ROUTES_AREA,
    title: 'WhatsApp Marketing',
    data: { path: WHATSAPP_STUDIO_ROUTE } satisfies RouteContribution,
    render: () => (
      <Suspense fallback={<PageLoader />}>
        <WhatsAppStudioPage />
      </Suspense>
    )
  },
  {
    id: 'whatsapp-studio.open',
    area: PALETTE_AREA,
    data: {
      id: 'whatsapp-studio.open',
      keywords: ['whatsapp', 'marketing', 'campaign', 'broadcast', 'studio'],
      label: 'Open WhatsApp Marketing',
      run: () => {
        window.location.hash = `#${WHATSAPP_STUDIO_ROUTE}`
        syncWorkspaceRoute(WHATSAPP_STUDIO_ROUTE)
      }
    } satisfies PaletteContribution
  }
])
