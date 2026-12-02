/**
 * YouTube Studio — route entry. This is the ONLY registration point for the page; the UI lives in
 * `src/app/studio/youtube/` and talks to the `youtube` plugin's REST router
 * (`plugins/youtube/dashboard/plugin_api.py`) through the namespace-scoped plugin REST door.
 *
 * Registers one route (`YOUTUBE_STUDIO_PATH`) and one palette command. A sidebar "Studio" section
 * links to the page with `host.navigate(YOUTUBE_STUDIO_PATH)` / a `sidebar.nav` row; this entry adds
 * no sidebar row of its own so it cannot duplicate one.
 */

import {
  host,
  type HermesPlugin,
  PALETTE_AREA,
  type PaletteContribution,
  type RouteContribution,
  ROUTES_AREA
} from '@hermes/plugin-sdk'

import { YOUTUBE_STUDIO_PATH, YouTubeStudioPage } from '@/app/studio/youtube'
import { YOUTUBE_LOCALES, YOUTUBE_PLUGIN_ID } from '@/app/studio/youtube/i18n'

const plugin: HermesPlugin = {
  id: YOUTUBE_PLUGIN_ID,
  name: 'YouTube Studio',
  description: 'Channel overview, analytics, uploads, playlists, comment approval and a content calendar.',
  defaultEnabled: true,
  register(ctx) {
    ctx.i18n.register(YOUTUBE_LOCALES)

    ctx.registerMany([
      {
        id: 'page',
        area: ROUTES_AREA,
        data: { path: YOUTUBE_STUDIO_PATH } satisfies RouteContribution,
        render: () => <YouTubeStudioPage />
      },
      {
        id: 'open',
        area: PALETTE_AREA,
        data: {
          id: 'youtube-studio.open',
          keywords: ['youtube', 'studio', 'videos', 'channel', 'analytics'],
          label: 'YouTube Studio',
          run: () => host.navigate(YOUTUBE_STUDIO_PATH)
        } satisfies PaletteContribution
      }
    ])
  }
}

export default plugin
