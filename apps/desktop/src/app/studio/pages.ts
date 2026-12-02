import type { ComponentType } from 'react'

/**
 * THE Studio route table. One entry per Studio page.
 *
 * Feature agents plug a real page in by setting `load` on their entry — nothing
 * else changes (no sidebar, route, palette, or i18n edits):
 *
 *   { id: 'youtube', path: '/studio-youtube', codicon: 'play-circle',
 *     load: () => import('./youtube') }          // default export = the page
 *
 * Entries without `load` render the shared Studio empty state. The page is
 * code-split: it is fetched the first time its route opens, never at boot.
 * Titles/taglines come from `t.studio.pages[id]`; add a locale key only when
 * adding a NEW entry.
 */
export type StudioPageId = 'meta' | 'voiceAgents' | 'whatsapp' | 'youtube'

export interface StudioPage {
  id: StudioPageId
  /** Codicon name for the sidebar row and palette. */
  codicon: string
  /** Lazy page module; omit to render the placeholder. */
  load?: () => Promise<{ default: ComponentType }>
  /** Single-segment absolute path (see `RouteContribution`). */
  path: string
}

export const STUDIO_PAGES: readonly StudioPage[] = [
  { id: 'youtube', path: '/studio-youtube', codicon: 'play-circle' },
  { id: 'meta', path: '/studio-meta', codicon: 'globe' },
  { id: 'whatsapp', path: '/studio-whatsapp', codicon: 'comment-discussion' },
  { id: 'voiceAgents', path: '/studio-voice-agents', codicon: 'mic' }
]
