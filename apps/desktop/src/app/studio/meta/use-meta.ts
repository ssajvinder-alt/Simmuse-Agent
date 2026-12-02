import { useStore } from '@nanostores/react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback } from 'react'

import { $activeGatewayProfile } from '@/store/profile'

import { metaApi } from './api'

/** Query keys are scoped to the active profile: a Meta connection belongs to one profile's `.env`. */
export function useMetaKeys() {
  const profile = useStore($activeGatewayProfile) || 'default'
  const client = useQueryClient()
  const key = useCallback((...parts: string[]) => ['meta-studio', profile, ...parts] as const, [profile])

  const invalidate = useCallback(
    (...parts: string[]) => client.invalidateQueries({ queryKey: ['meta-studio', profile, ...parts] }),
    [client, profile]
  )

  return { invalidate, key }
}

export function useStatusQuery() {
  const { key } = useMetaKeys()

  return useQuery({ queryFn: metaApi.status, queryKey: key('status'), refetchInterval: 30_000 })
}
