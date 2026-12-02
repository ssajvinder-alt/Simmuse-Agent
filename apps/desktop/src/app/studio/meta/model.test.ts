import { describe, expect, it } from 'vitest'

import {
  awaitingApproval,
  captionStats,
  formatCooldown,
  groupByDay,
  localInputToIso,
  setupGaps,
  statusTone
} from './model'
import type { MetaPost } from './types'

const post = (id: number, scheduled_at: null | number, status: MetaPost['status'] = 'scheduled'): MetaPost => ({
  approved_by: null,
  caption: '',
  error: null,
  id,
  kind: 'post',
  link: '',
  media_ids: [],
  origin: 'human',
  page_id: 'P1',
  permalink: null,
  platform: 'instagram',
  scheduled_at,
  status
})

describe('captionStats', () => {
  it('flags Instagram captions over the character or hashtag limits only', () => {
    expect(captionStats('x'.repeat(2201), 'instagram').overLimit).toBe(true)
    expect(captionStats('#a '.repeat(31), 'instagram')).toMatchObject({ hashtags: 31, overLimit: true })
    expect(captionStats('#a '.repeat(30), 'instagram').overLimit).toBe(false)
    expect(captionStats('x'.repeat(5000), 'facebook').overLimit).toBe(false)
  })
})

describe('groupByDay', () => {
  it('orders days soonest first and puts unscheduled posts last', () => {
    const day = 86_400
    const base = Math.floor(new Date(2030, 0, 10, 12).getTime() / 1000)
    const groups = groupByDay([post(1, null, 'draft'), post(2, base + day), post(3, base), post(4, base + 60)])

    expect(groups.map(g => g.posts.map(p => p.id))).toEqual([[3, 4], [2], [1]])
    expect(groups[2].day).toBe('unscheduled')
  })
})

describe('approval and status helpers', () => {
  it('only pending_approval posts await a person', () => {
    expect(awaitingApproval(post(1, 1, 'pending_approval'))).toBe(true)
    expect(awaitingApproval(post(1, 1, 'scheduled'))).toBe(false)
  })

  it('maps failures to the bad tone and published to good', () => {
    expect(statusTone('failed')).toBe('bad')
    expect(statusTone('published')).toBe('good')
    expect(statusTone('pending_approval')).toBe('warn')
  })
})

describe('localInputToIso', () => {
  it('returns undefined for empty or invalid input and a UTC ISO string otherwise', () => {
    expect(localInputToIso('')).toBeUndefined()
    expect(localInputToIso('not a date')).toBeUndefined()
    expect(localInputToIso('2030-01-10T12:00')).toMatch(/^2030-01-10T\d\d:\d\d:00\.000Z$/)
  })
})

describe('formatCooldown', () => {
  it('uses seconds, minutes, then hours', () => {
    expect(formatCooldown(30)).toBe('30s')
    expect(formatCooldown(600)).toBe('10 min')
    expect(formatCooldown(7200)).toBe('2 h')
  })
})

describe('setupGaps', () => {
  it('lists the steps still missing in the order a person must do them', () => {
    expect(setupGaps({ app_configured: false, connected: false, redirect_configured: false })).toEqual([
      'app',
      'redirect',
      'connect'
    ])
    expect(setupGaps({ app_configured: true, connected: false, redirect_configured: true })).toEqual(['connect'])
    expect(setupGaps({ app_configured: true, connected: true, redirect_configured: true })).toEqual([])
  })
})
