import type { AnalyticsResult, YouTubeErrorDetail } from './types'

const COMPACT = new Intl.NumberFormat('en', { maximumFractionDigits: 1, notation: 'compact' })

export const formatCount = (n: number): string => COMPACT.format(n)

/** `PT1H2M3S` → `1:02:03`; `PT45S` → `0:45`. Unparseable input returns ''. */
export function formatDuration(iso: string): string {
  const m = /^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$/.exec(iso)

  if (!m) {
    return ''
  }

  const [h, min, s] = [Number(m[1] ?? 0), Number(m[2] ?? 0), Number(m[3] ?? 0)]
  const pad = (n: number) => String(n).padStart(2, '0')

  return h ? `${h}:${pad(min)}:${pad(s)}` : `${min}:${pad(s)}`
}

/** Comma/newline separated tags → trimmed, de-duplicated, empty-free. */
export function parseTags(raw: string): string[] {
  return [
    ...new Set(
      raw
        .split(/[,\n]/)
        .map(t => t.trim())
        .filter(Boolean)
    )
  ]
}

const isoDay = (d: Date) => d.toISOString().slice(0, 10)

/** Inclusive `[start, end]` day strings for the last `days` days ending today (UTC). */
export function lastDays(days: number, now = new Date()): { end: string; start: string } {
  const start = new Date(now)
  start.setUTCDate(start.getUTCDate() - (days - 1))

  return { end: isoDay(now), start: isoDay(start) }
}

/** `datetime-local` value (local wall time, no zone) → RFC 3339 UTC, or '' when blank/invalid. */
export function localToRfc3339(value: string): string {
  if (!value) {
    return ''
  }

  const d = new Date(value)

  return Number.isNaN(d.getTime()) ? '' : d.toISOString().replace(/\.\d{3}Z$/, 'Z')
}

/** RFC 3339 → `datetime-local` value in the viewer's zone ('' when blank/invalid). */
export function rfc3339ToLocal(value: string): string {
  const d = new Date(value)

  if (!value || Number.isNaN(d.getTime())) {
    return ''
  }

  const pad = (n: number) => String(n).padStart(2, '0')

  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

/** Column totals for an analytics result (all numeric columns). */
export function sumColumns(result: AnalyticsResult): Record<string, number> {
  const totals: Record<string, number> = {}

  for (const record of result.records) {
    for (const [key, value] of Object.entries(record)) {
      if (typeof value === 'number') {
        totals[key] = (totals[key] ?? 0) + value
      }
    }
  }

  return totals
}

export interface ParsedError {
  code: YouTubeErrorDetail['code'] | 'unknown'
  message: string
  reauth: boolean
}

/**
 * Plugin REST failures reach the renderer as `Error("<status>: <json body>")`. Pull the router's
 * structured `detail` out when there is one; otherwise keep the raw text.
 */
export function parseError(error: unknown): ParsedError {
  const raw = error instanceof Error ? error.message : String(error ?? '')
  const body = raw.replace(/^[^{]*?(?=\{)/, '')

  try {
    const detail = (JSON.parse(body) as { detail?: Partial<YouTubeErrorDetail> | string }).detail

    if (detail && typeof detail === 'object' && typeof detail.message === 'string') {
      return { code: detail.code ?? 'unknown', message: detail.message, reauth: Boolean(detail.reauth) }
    }

    if (typeof detail === 'string') {
      return { code: 'unknown', message: detail, reauth: false }
    }
  } catch {
    // not JSON: fall through to the raw text
  }

  return { code: 'unknown', message: raw, reauth: false }
}
