import './register'

import { describe, expect, it } from 'vitest'

import { contributedRoutes } from '@/app/routes'
import { registry } from '@/contrib/registry'

import { YOUTUBE_STUDIO_PATH } from './index'

describe('YouTube Studio route entry', () => {
  it('mounts exactly one contributed page at its path and one palette command', () => {
    expect(contributedRoutes().filter(r => r.path === YOUTUBE_STUDIO_PATH)).toHaveLength(1)
    expect(registry.getArea('palette').filter(c => c.id === 'youtube-studio.open')).toHaveLength(1)
  })
})
