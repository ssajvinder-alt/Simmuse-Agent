/** Pure helpers for the Meta Studio page. */

import type { MetaPlatform, MetaPost, PostStatus } from './types'

export const IG_CAPTION_MAX = 2200
export const IG_HASHTAG_MAX = 30

export type Tone = 'bad' | 'good' | 'neutral' | 'warn'

const STATUS_TONE: Record<PostStatus, Tone> = {
  cancelled: 'neutral',
  draft: 'neutral',
  failed: 'bad',
  pending_approval: 'warn',
  published: 'good',
  publishing: 'warn',
  scheduled: 'good'
}

export const statusTone = (status: PostStatus): Tone => STATUS_TONE[status] ?? 'neutral'

/** Posts a person still has to act on before anything is published. */
export const awaitingApproval = (post: MetaPost): boolean => post.status === 'pending_approval'

export interface CaptionStats {
  chars: number
  hashtags: number
  overLimit: boolean
}

export function captionStats(caption: string, platform: MetaPlatform): CaptionStats {
  const hashtags = (caption.match(/#/g) ?? []).length

  return {
    chars: caption.length,
    hashtags,
    overLimit: platform === 'instagram' && (caption.length > IG_CAPTION_MAX || hashtags > IG_HASHTAG_MAX)
  }
}

/** `<input type="datetime-local">` value → ISO string with the local UTC offset ('' → undefined). */
export function localInputToIso(value: string): string | undefined {
  if (!value) {
    return undefined
  }

  const date = new Date(value)

  return Number.isNaN(date.getTime()) ? undefined : date.toISOString()
}

export interface DayGroup {
  /** `YYYY-MM-DD` in the viewer's local time, or `unscheduled`. */
  day: string
  posts: MetaPost[]
}

const localDay = (epochSeconds: number): string => {
  const d = new Date(epochSeconds * 1000)

  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/** Calendar view: posts grouped by local day, soonest first, unscheduled last. */
export function groupByDay(posts: readonly MetaPost[]): DayGroup[] {
  const groups = new Map<string, MetaPost[]>()

  for (const post of [...posts].sort((a, b) => (a.scheduled_at ?? Infinity) - (b.scheduled_at ?? Infinity))) {
    const day = post.scheduled_at ? localDay(post.scheduled_at) : 'unscheduled'
    groups.set(day, [...(groups.get(day) ?? []), post])
  }

  return [...groups.entries()]
    .map(([day, items]) => ({ day, posts: items }))
    .sort((a, b) => (a.day === 'unscheduled' ? 1 : b.day === 'unscheduled' ? -1 : a.day.localeCompare(b.day)))
}

export function formatCooldown(seconds: number): string {
  if (seconds < 90) {
    return `${Math.max(1, Math.round(seconds))}s`
  }

  return seconds < 5400 ? `${Math.round(seconds / 60)} min` : `${Math.round(seconds / 3600)} h`
}

/** Setup steps that are still missing, in the order the person must do them. */
export function setupGaps(status: { app_configured: boolean; connected: boolean; redirect_configured: boolean }): Array<
  'app' | 'connect' | 'redirect'
> {
  if (!status.app_configured) {
    return ['app', 'redirect', 'connect']
  }

  if (!status.redirect_configured) {
    return ['redirect', 'connect']
  }

  return status.connected ? [] : ['connect']
}
