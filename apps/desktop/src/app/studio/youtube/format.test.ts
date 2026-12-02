import { describe, expect, it } from 'vitest'

import {
  formatDuration,
  lastDays,
  localToRfc3339,
  parseError,
  parseTags,
  rfc3339ToLocal,
  sumColumns
} from './format'

describe('parseError', () => {
  it('reads the router detail out of the desktop error wrapper and flags reauth', () => {
    const e = new Error(
      '424: {"detail":{"code":"youtube_auth","message":"Token has been revoked.","reauth":true}}'
    )

    expect(parseError(e)).toEqual({ code: 'youtube_auth', message: 'Token has been revoked.', reauth: true })
  })

  it('handles a plain string detail and non-JSON text', () => {
    expect(parseError(new Error('404: {"detail":"Not Found"}')).message).toBe('Not Found')
    expect(parseError(new Error('socket closed')).message).toBe('socket closed')
  })
})

describe('input normalisation', () => {
  it('turns tag text into trimmed, de-duplicated tags', () => {
    expect(parseTags('a, b,\n a ,, c')).toEqual(['a', 'b', 'c'])
  })

  it('round-trips a scheduled time through datetime-local and RFC 3339 (UTC, no millis)', () => {
    const rfc = localToRfc3339('2027-03-04T09:30')

    expect(rfc).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00Z$/)
    expect(rfc3339ToLocal(rfc)).toBe('2027-03-04T09:30')
    expect(localToRfc3339('')).toBe('')
    expect(localToRfc3339('not a date')).toBe('')
  })

  it('formats ISO durations', () => {
    expect(formatDuration('PT1H2M3S')).toBe('1:02:03')
    expect(formatDuration('PT45S')).toBe('0:45')
    expect(formatDuration('P1D')).toBe('')
  })
})

describe('analytics helpers', () => {
  it('builds an inclusive range ending today', () => {
    expect(lastDays(7, new Date('2026-12-02T10:00:00Z'))).toEqual({ end: '2026-12-02', start: '2026-11-26' })
  })

  it('sums numeric columns across day rows and ignores dimensions', () => {
    const totals = sumColumns({
      columns: ['day', 'views'],
      records: [
        { day: '2026-11-01', views: 5 },
        { day: '2026-11-02', views: 7 }
      ],
      rows: []
    })

    expect(totals).toEqual({ views: 12 })
  })
})
