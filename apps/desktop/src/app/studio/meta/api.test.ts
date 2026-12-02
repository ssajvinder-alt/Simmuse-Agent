import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { metaApi } from './api'

describe('metaApi', () => {
  let api: ReturnType<typeof vi.fn>

  beforeEach(() => {
    api = vi.fn().mockResolvedValue({ post: {}, reply: {}, posts: [], media: [], items: [], replies: [] })
    Object.defineProperty(window, 'hermesDesktop', { configurable: true, value: { api } })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    Reflect.deleteProperty(window, 'hermesDesktop')
  })

  it('talks only to the meta_studio plugin namespace', async () => {
    await metaApi.status()
    await metaApi.refreshAccounts()
    await metaApi.insights('instagram', 7)

    for (const [request] of api.mock.calls) {
      expect(request.path).toMatch(/^\/api\/plugins\/meta_studio\//)
    }
  })

  it('sends the edited reply text with the approve-and-send call, as a POST', async () => {
    await metaApi.approveAndSend(12, 'edited by a person')

    expect(api).toHaveBeenCalledWith(
      expect.objectContaining({
        body: { text: 'edited by a person' },
        method: 'POST',
        path: '/api/plugins/meta_studio/replies/12/approve-and-send'
      })
    )
  })

  it('has no call that sends a reply except the explicit approve-and-send', () => {
    expect(Object.keys(metaApi).filter(name => /send/i.test(name))).toEqual(['approveAndSend'])
  })

  it('builds insights queries without empty params', async () => {
    await metaApi.insights('facebook', 30)

    expect(api.mock.calls[0][0].path).toBe('/api/plugins/meta_studio/insights?platform=facebook&days=30')
  })

  it('unwraps list envelopes', async () => {
    api.mockResolvedValueOnce({ posts: [{ id: 1 }] })

    await expect(metaApi.posts()).resolves.toEqual([{ id: 1 }])
  })
})
