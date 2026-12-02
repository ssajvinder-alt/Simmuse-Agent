/**
 * YouTube Studio — THE route entry. Importing this module (one marked line in
 * `app/contrib/controller.tsx`) registers the page as a contributed route plus a ⌘K command; there
 * is no other wiring. A "Studio" sidebar section links to it by navigating to `YOUTUBE_STUDIO_PATH`
 * (or with a `sidebar.nav` row), so this entry adds no sidebar row of its own that could duplicate one.
 *
 * The page talks to the `youtube` backend plugin's REST router (`plugins/youtube/dashboard/plugin_api.py`).
 */

import { PALETTE_AREA, type PaletteContribution } from '@/app/command-palette/contrib'
import { type RouteContribution, ROUTES_AREA, syncWorkspaceRoute } from '@/app/routes'
import { registry } from '@/contrib/registry'
import { registerPluginLocales } from '@/i18n/plugin-i18n'

import { YOUTUBE_LOCALES, YOUTUBE_PLUGIN_ID } from './i18n'

import { YOUTUBE_STUDIO_PATH, YouTubeStudioPage } from './index'

registerPluginLocales(YOUTUBE_PLUGIN_ID, YOUTUBE_LOCALES)

registry.registerMany([
  {
    area: ROUTES_AREA,
    data: { path: YOUTUBE_STUDIO_PATH } satisfies RouteContribution,
    id: 'youtube-studio',
    render: () => <YouTubeStudioPage />,
    title: 'YouTube Studio'
  },
  {
    area: PALETTE_AREA,
    data: {
      id: 'youtube-studio.open',
      keywords: ['youtube', 'studio', 'videos', 'channel', 'analytics'],
      label: 'YouTube Studio',
      run: () => {
        window.location.hash = `#${YOUTUBE_STUDIO_PATH}`
        syncWorkspaceRoute(YOUTUBE_STUDIO_PATH)
      }
    } satisfies PaletteContribution,
    id: 'youtube-studio.open'
  }
])
