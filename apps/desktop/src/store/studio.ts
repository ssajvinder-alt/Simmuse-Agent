import { Codecs, persistentAtom } from '@/lib/persisted'

// Window-level presentation only (global scope): whether the sidebar's Studio
// section is expanded. Open by default so the entries are discoverable.
export const $sidebarStudioOpen = persistentAtom('hermes.desktop.sidebarStudioOpen', true, Codecs.bool)

export function setSidebarStudioOpen(open: boolean) {
  $sidebarStudioOpen.set(open)
}
