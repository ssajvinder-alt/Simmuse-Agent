import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const rest = vi.hoisted(() => vi.fn())

vi.mock('@/api/plugins', () => ({
  pluginRest: (plugin: string, path: string, opts?: { body?: unknown; method?: string }) => rest(plugin, path, opts)
}))

vi.mock('@/store/notifications', () => ({ notify: vi.fn(), notifyError: vi.fn() }))

import { WhatsAppStudioPage } from './index'

const OVERVIEW = {
  active_campaigns: 0,
  configured: true,
  contacts: { none: 1, opted_in: 2, opted_out: 0, total: 3 },
  delivery_rate: 0,
  limits: { daily_cap: 250, min_hours_between_marketing: 24, rate_limit_per_second: 10 },
  messages: { delivered: 0, failed: 0, read: 0, replied: 0, sent: 0 },
  read_rate: 0,
  reply_rate: 0,
  unread_replies: 1,
  waba_configured: true
}

const nowSeconds = () => Date.now() / 1000

function route(overrides: Record<string, unknown> = {}) {
  const table: Record<string, unknown> = {
    '/overview': OVERVIEW,
    '/contacts?limit=200': { items: [], total: 0 },
    '/templates': [],
    '/campaigns': [],
    '/lists': [],
    ...overrides
  }

  rest.mockImplementation(async (_plugin: string, path: string, opts?: { method?: string }) => {
    const hit = table[`${opts?.method ?? 'GET'} ${path}`] ?? table[path]

    if (hit === undefined) {
      throw new Error(`unmocked ${opts?.method ?? 'GET'} ${path}`)
    }

    return hit
  })
}

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })

  return render(
    <QueryClientProvider client={client}>
      <WhatsAppStudioPage />
    </QueryClientProvider>
  )
}

beforeEach(() => {
  rest.mockReset()
})
afterEach(cleanup)

describe('WhatsApp Studio', () => {
  it('shows a recovery message when the backend plugin is unavailable', async () => {
    rest.mockImplementation(async () => {
      throw new Error('404')
    })
    renderPage()

    expect(await screen.findByText('Could not reach the WhatsApp Marketing service')).toBeTruthy()
    expect(screen.getByText(/plugins\.enabled/)).toBeTruthy()
  })

  it('warns when credentials are missing but still lets the user prepare contacts', async () => {
    route({ '/overview': { ...OVERVIEW, configured: false } })
    renderPage()

    expect(await screen.findByText(/Connect your WhatsApp Business account/)).toBeTruthy()
  })

  it('keeps the CSV import button disabled until the attestation names a consent source', async () => {
    route()
    renderPage()
    fireEvent.click(await screen.findByRole('tab', { name: 'Contacts' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Import CSV' }))

    const csv = await screen.findByLabelText('or paste CSV text')
    fireEvent.change(csv, { target: { value: 'phone,name,opt_in\n919876543210,Asha,yes\n' } })

    const run = screen.getByRole('button', { name: /^Import \(1\)/ })
    expect((run as HTMLButtonElement).disabled).toBe(false)
    expect(screen.getByText(/imported as contacts with no consent/)).toBeTruthy()

    fireEvent.click(screen.getByRole('checkbox'))
    expect((run as HTMLButtonElement).disabled).toBe(true)
    expect(screen.getByText('Name the consent source to attest.')).toBeTruthy()

    fireEvent.change(screen.getByLabelText('Where did these contacts agree?'), { target: { value: 'web form' } })
    expect((run as HTMLButtonElement).disabled).toBe(false)

    route({
      'POST /contacts/import': {
        blocked_opted_out: 0,
        created: 1,
        duplicates: 0,
        invalid: [],
        no_consent: 0,
        opted_in: 1,
        total_rows: 1,
        updated: 0
      }
    })
    fireEvent.click(run)
    await waitFor(() =>
      expect(rest).toHaveBeenCalledWith(
        'whatsapp-marketing',
        '/contacts/import',
        expect.objectContaining({ body: expect.objectContaining({ attest_consent: true, consent_source: 'web form' }) })
      )
    )
  })

  it('disables replying once the 24-hour window has closed and explains why', async () => {
    const thread = (lastInboundHoursAgo: number) => ({
      consent_status: 'none',
      contact_id: 1,
      last_at: nowSeconds(),
      last_body: 'hello',
      last_inbound_at: nowSeconds() - lastInboundHoursAgo * 3600,
      name: 'Asha',
      phone: '919876543210',
      unread: 1,
      window_open: lastInboundHoursAgo < 24
    })

    const detail = (hoursAgo: number) => ({
      contact: { ...thread(hoursAgo), attrs: {}, consent_at: null, consent_source: '', id: 1, tags: [] },
      messages: [{ at: nowSeconds() - hoursAgo * 3600, body: 'hello', direction: 'in', id: 1, kind: 'text' }]
    })

    route({ '/inbox': [thread(30)], '/inbox/919876543210': detail(30) })
    renderPage()
    fireEvent.click(await screen.findByRole('tab', { name: /Inbox/ }))
    fireEvent.click(await screen.findByText('Asha'))

    expect(await screen.findByText(/24-hour window has closed/)).toBeTruthy()
    expect(screen.queryByPlaceholderText('Write a reply')).toBeNull()
    cleanup()

    route({ '/inbox': [thread(2)], '/inbox/919876543210': detail(2) })
    renderPage()
    fireEvent.click(await screen.findByRole('tab', { name: /Inbox/ }))
    fireEvent.click(await screen.findByText('Asha'))

    expect(await screen.findByPlaceholderText('Write a reply')).toBeTruthy()
    expect(screen.getByText(/Reply window open for 21h/)).toBeTruthy()
  })
})
