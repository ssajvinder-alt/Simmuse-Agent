import { lazy, Suspense } from 'react'

import { PageLoader } from '@/components/page-loader'
import type { Contribution } from '@/contrib/types'

import { type RouteContribution, ROUTES_AREA } from '../../routes'

/** One segment (contributed routes are single-segment). The Studio nav can link here. */
export const VOICE_STUDIO_ROUTE = '/voice-studio'

const VoiceStudioPage = lazy(async () => ({ default: (await import('./index')).VoiceStudioPage }))

export const voiceStudioRoute: Contribution = {
  area: ROUTES_AREA,
  data: { path: VOICE_STUDIO_ROUTE } satisfies RouteContribution,
  id: 'studio-voice',
  render: () => (
    <Suspense fallback={<PageLoader />}>
      <VoiceStudioPage />
    </Suspense>
  ),
  title: 'Voice Studio'
}
