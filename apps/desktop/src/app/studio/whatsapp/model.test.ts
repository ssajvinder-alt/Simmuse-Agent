import { describe, expect, it } from 'vitest'

import {
  buildSegment,
  formatWindow,
  importBlocker,
  inspectCsv,
  parseList,
  percent,
  startBlockers,
  windowRemainingMs
} from './model'

describe('inspectCsv', () => {
  it('detects the phone and consent columns and counts data rows', () => {
    const csv = '\uFEFFName,Mobile,Opt_In\nAsha,9198,yes\nRavi,9199,\n'

    expect(inspectCsv(csv)).toEqual({ hasConsentColumn: true, hasPhoneColumn: true, rows: 2 })
  })

  it('flags a file with no phone column', () => {
    expect(inspectCsv('name,email\nA,a@b.c')).toMatchObject({ hasPhoneColumn: false, hasConsentColumn: false })
  })
})

describe('importBlocker', () => {
  const csv = { hasConsentColumn: true, hasPhoneColumn: true, rows: 3 }

  it('blocks attesting consent without naming where it was given', () => {
    expect(importBlocker(csv, { attest: true, source: '  ' })).toBe('attest-needs-source')
  })

  it('allows a plain import (rows stay no-consent) and an attested import with a source', () => {
    expect(importBlocker(csv, { attest: false, source: '' })).toBeNull()
    expect(importBlocker(csv, { attest: true, source: 'web form' })).toBeNull()
  })

  it('blocks a file without a phone column', () => {
    expect(importBlocker({ ...csv, hasPhoneColumn: false }, { attest: false, source: '' })).toBe('no-phone-column')
  })
})

describe('24-hour window', () => {
  const now = Date.UTC(2026, 0, 2, 12, 0, 0)
  const inboundAt = (hoursAgo: number) => (now - hoursAgo * 3600_000) / 1000

  it("counts down from the contact's last message and closes at 24h", () => {
    expect(formatWindow(windowRemainingMs(inboundAt(1), now))).toBe('23h 0m')
    expect(windowRemainingMs(inboundAt(24), now)).toBe(0)
    expect(windowRemainingMs(inboundAt(30), now)).toBe(0)
  })

  it('is closed when the contact never wrote', () => {
    expect(windowRemainingMs(null, now)).toBe(0)
    expect(formatWindow(5 * 60_000)).toBe('5m')
  })
})

describe('campaign helpers', () => {
  it('builds a segment from form text and omits empty parts', () => {
    expect(
      buildSegment({ attrKey: 'city', attrValue: 'Delhi', excludeTags: 'Snooze; test', tagsAny: ' VIP, vip ,' })
    ).toEqual({
      attrs: { city: 'Delhi' },
      exclude_tags: ['snooze', 'test'],
      tags_any: ['vip']
    })
    expect(buildSegment({ attrKey: '', attrValue: 'x', excludeTags: '', tagsAny: '' })).toEqual({})
  })

  it('blocks starting when the template is unapproved, nobody is eligible or params are missing', () => {
    expect(startBlockers({ eligible: 5, missing_params: 0, template_status: 'APPROVED' })).toEqual([])
    expect(startBlockers({ eligible: 0, missing_params: 2, template_status: 'PENDING' })).toEqual([
      'template-not-approved',
      'no-eligible-contacts',
      'missing-params'
    ])
  })

  it('formats rates', () => {
    expect(percent(0.5)).toBe('50%')
    expect(percent(0.025)).toBe('2.5%')
    expect(percent(0)).toBe('0%')
    expect(parseList('a, B\nb')).toEqual(['a', 'b'])
  })
})
