// Pure helpers for the WhatsApp Studio screens. The backend is the authority on consent and the
// 24-hour window; these only shape what the UI shows and block obviously-unsafe form submissions.

import type { CampaignStatus, ConsentStatus, Segment, TemplateStatus } from './types'

export type Tone = 'bad' | 'good' | 'muted' | 'warn'

export const CONSENT_TONE: Record<ConsentStatus, Tone> = { none: 'warn', opted_in: 'good', opted_out: 'bad' }

export const TEMPLATE_TONE: Record<TemplateStatus, Tone> = {
  APPROVED: 'good',
  DISABLED: 'bad',
  DRAFT: 'muted',
  FLAGGED: 'warn',
  IN_APPEAL: 'warn',
  PAUSED: 'warn',
  PENDING: 'warn',
  REJECTED: 'bad'
}

export const CAMPAIGN_TONE: Record<CampaignStatus, Tone> = {
  cancelled: 'muted',
  completed: 'good',
  draft: 'muted',
  paused: 'warn',
  running: 'good',
  scheduled: 'warn'
}

export function percent(rate: number): string {
  return `${(rate * 100).toFixed(rate > 0 && rate < 0.1 ? 1 : 0)}%`
}

export function parseList(text: string): string[] {
  return [
    ...new Set(
      text
        .split(/[,;\n]/)
        .map(part => part.trim().toLowerCase())
        .filter(Boolean)
    )
  ]
}

export function buildSegment(input: {
  attrKey: string
  attrValue: string
  excludeTags: string
  tagsAny: string
}): Segment {
  const segment: Segment = {}
  const any = parseList(input.tagsAny)
  const exclude = parseList(input.excludeTags)

  if (any.length) {
    segment.tags_any = any
  }

  if (exclude.length) {
    segment.exclude_tags = exclude
  }

  if (input.attrKey.trim() && input.attrValue.trim()) {
    segment.attrs = { [input.attrKey.trim()]: input.attrValue.trim() }
  }

  return segment
}

export interface CsvInspection {
  hasConsentColumn: boolean
  hasPhoneColumn: boolean
  rows: number
}

const PHONE_COLUMNS = ['phone', 'mobile', 'whatsapp', 'number', 'phone_number', 'msisdn']
const CONSENT_COLUMNS = ['opt_in', 'optin', 'consent']

export function inspectCsv(text: string): CsvInspection {
  const lines = text
    .replace(/^\uFEFF/, '')
    .split(/\r?\n/)
    .filter(line => line.trim())

  const header = (lines[0] ?? '').split(',').map(cell => cell.trim().replace(/^"|"$/g, '').toLowerCase())

  return {
    hasConsentColumn: header.some(cell => CONSENT_COLUMNS.includes(cell)),
    hasPhoneColumn: header.some(cell => PHONE_COLUMNS.includes(cell)),
    rows: Math.max(0, lines.length - 1)
  }
}

/** Any CSV with a phone column may be imported, but rows only become opted-in when the operator
 *  names the consent source AND attests to it; the form blocks that half-state. */
export function importBlocker(
  inspection: CsvInspection,
  form: { attest: boolean; source: string }
): 'attest-needs-source' | 'no-phone-column' | null {
  if (!inspection.hasPhoneColumn) {
    return 'no-phone-column'
  }

  if (form.attest && !form.source.trim()) {
    return 'attest-needs-source'
  }

  return null
}

const WINDOW_MS = 24 * 3600 * 1000

/** Milliseconds left in the 24h customer-service window (0 when closed or never opened). */
export function windowRemainingMs(lastInboundAt: null | number | undefined, nowMs: number): number {
  if (!lastInboundAt) {
    return 0
  }

  return Math.max(0, lastInboundAt * 1000 + WINDOW_MS - nowMs)
}

export function formatWindow(ms: number): string {
  const minutes = Math.floor(ms / 60_000)

  return minutes >= 60 ? `${Math.floor(minutes / 60)}h ${minutes % 60}m` : `${minutes}m`
}

/** The ways a preview can make a campaign unsafe to start, most blocking first. */
export function startBlockers(preview: {
  eligible: number
  missing_params: number
  template_status: string
}): string[] {
  const blockers: string[] = []

  if (preview.template_status !== 'APPROVED') {
    blockers.push('template-not-approved')
  }

  if (preview.eligible === 0) {
    blockers.push('no-eligible-contacts')
  }

  if (preview.missing_params > 0) {
    blockers.push('missing-params')
  }

  return blockers
}
