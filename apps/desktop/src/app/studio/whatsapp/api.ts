import { pluginRest } from '@/api/plugins'

import type {
  AudiencePreview,
  Campaign,
  CampaignStats,
  Contact,
  ContactList,
  ImportReport,
  InboxMessage,
  InboxThread,
  MessageTemplate,
  Overview,
  Segment
} from './types'

// Every call is scoped to the whatsapp-marketing plugin's own backend namespace.
const PLUGIN_ID = 'whatsapp-marketing'

const get = <T>(path: string) => pluginRest<T>(PLUGIN_ID, path)
const send = <T>(path: string, method: string, body?: unknown) => pluginRest<T>(PLUGIN_ID, path, { body, method })

export interface CampaignDraft {
  language: string
  list_id: null | number
  name: string
  params: string[]
  segment: Segment
  template_name: string
}

export interface TemplateDraft {
  body: string
  category: string
  footer: string
  header: string
  language: string
  name: string
  submit: boolean
}

export interface ContactsQuery {
  consent?: string
  search?: string
  tag?: string
}

export const keys = {
  campaigns: ['wa-studio', 'campaigns'] as const,
  contacts: (q: ContactsQuery) => ['wa-studio', 'contacts', q] as const,
  inbox: ['wa-studio', 'inbox'] as const,
  lists: ['wa-studio', 'lists'] as const,
  overview: ['wa-studio', 'overview'] as const,
  root: ['wa-studio'] as const,
  templates: ['wa-studio', 'templates'] as const,
  thread: (phone: string) => ['wa-studio', 'thread', phone] as const
}

export const getOverview = () => get<Overview>('/overview')

export const getContacts = (q: ContactsQuery) => {
  const params = new URLSearchParams({ limit: '200' })

  for (const [key, value] of Object.entries(q)) {
    if (value) {
      params.set(key, value)
    }
  }

  return get<{ items: Contact[]; total: number }>(`/contacts?${params}`)
}

export const getLists = () => get<ContactList[]>('/lists')

export const importContacts = (body: {
  attest_consent: boolean
  consent_source: string
  csv: string
  list_name: string
}) => send<ImportReport>('/contacts/import', 'POST', body)

export const recordOptIn = (body: { evidence: string; name: string; phone: string; source: string }) =>
  send<Contact>('/contacts/opt-in', 'POST', body)

export const recordOptOut = (phone: string) => send<Contact>('/contacts/opt-out', 'POST', { phone })

export const getTemplates = () => get<MessageTemplate[]>('/templates')

export const syncTemplates = () => send<{ synced: number }>('/templates/sync', 'POST')

export const saveTemplate = (body: TemplateDraft) => send<MessageTemplate>('/templates', 'POST', body)

export const submitTemplate = (name: string, language: string) =>
  send<MessageTemplate>(`/templates/${encodeURIComponent(name)}/${encodeURIComponent(language)}/submit`, 'POST')

export const getCampaigns = () => get<Campaign[]>('/campaigns')

export const getCampaign = (id: number) => get<Campaign & { stats: CampaignStats }>(`/campaigns/${id}`)

export const previewAudience = (body: CampaignDraft) => send<AudiencePreview>('/campaigns/preview', 'POST', body)

export const createCampaign = (body: CampaignDraft) => send<Campaign>('/campaigns', 'POST', body)

export const scheduleCampaign = (id: number, at: null | number) =>
  send<Campaign>(`/campaigns/${id}/schedule`, 'POST', { at })

export const campaignAction = (id: number, action: 'cancel' | 'pause' | 'resume') =>
  send<Campaign>(`/campaigns/${id}/${action}`, 'POST')

export const kickSender = () => send<{ started: boolean }>('/tick', 'POST')

export const getInbox = () => get<InboxThread[]>('/inbox')

export const getThread = (phone: string) =>
  get<{ contact: Contact | null; messages: InboxMessage[] }>(`/inbox/${encodeURIComponent(phone)}`)

export const sendReply = (phone: string, text: string) =>
  send<{ wamid: string }>(`/inbox/${encodeURIComponent(phone)}/reply`, 'POST', { text })
