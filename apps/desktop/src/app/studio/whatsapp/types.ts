export type ConsentStatus = 'none' | 'opted_in' | 'opted_out'

export type TemplateStatus =
  'APPROVED' | 'DISABLED' | 'DRAFT' | 'FLAGGED' | 'IN_APPEAL' | 'PAUSED' | 'PENDING' | 'REJECTED'

export type CampaignStatus = 'cancelled' | 'completed' | 'draft' | 'paused' | 'running' | 'scheduled'

export interface Contact {
  attrs: Record<string, string>
  consent_at: null | number
  consent_source: string
  consent_status: ConsentStatus
  id: number
  last_inbound_at: null | number
  name: string
  phone: string
  tags: string[]
}

export interface ContactList {
  id: number
  members: number
  name: string
  opted_in: number
}

export interface ImportReport {
  blocked_opted_out: number
  created: number
  duplicates: number
  invalid: { line: number; reason: string; value: string }[]
  no_consent: number
  opted_in: number
  total_rows: number
  updated: number
}

export interface MessageTemplate {
  category: 'AUTHENTICATION' | 'MARKETING' | 'UTILITY'
  components: { buttons?: { text: string; type: string }[]; text?: string; type: string }[]
  language: string
  name: string
  reason: string
  status: TemplateStatus
}

export interface Segment {
  attrs?: Record<string, string>
  exclude_tags?: string[]
  tags_all?: string[]
  tags_any?: string[]
}

export interface Campaign {
  id: number
  language: string
  list_id: null | number
  name: string
  params: string[]
  scheduled_at: null | number
  segment: Segment
  status: CampaignStatus
  template_name: string
}

export interface CampaignStats {
  delivered: number
  delivery_rate: number
  errors: Record<string, number>
  failed: number
  opt_out_rate: number
  opt_outs: number
  queued: number
  read: number
  read_rate: number
  replied: number
  reply_rate: number
  sent: number
  skipped: number
  total: number
}

export interface AudiencePreview {
  daily_cap: number
  eligible: number
  estimated_seconds: number
  excluded: Record<string, number>
  exceeds_daily_cap: boolean
  missing_params: number
  sample: { name: string; params: null | string[]; phone: string }[]
  template_status: string
}

export interface Overview {
  active_campaigns: number
  configured: boolean
  contacts: Record<ConsentStatus | 'total', number>
  delivery_rate: number
  limits: { daily_cap: number; min_hours_between_marketing: number; rate_limit_per_second: number }
  messages: { delivered: number; failed: number; read: number; replied: number; sent: number }
  read_rate: number
  reply_rate: number
  unread_replies: number
  waba_configured: boolean
}

export interface InboxThread {
  consent_status: ConsentStatus | null
  contact_id: null | number
  last_at: number
  last_body: string
  last_inbound_at: null | number
  name: null | string
  phone: string
  unread: number
  window_open: boolean
}

export interface InboxMessage {
  at: number
  body: string
  direction: 'in' | 'out'
  id: number
  kind: string
}
