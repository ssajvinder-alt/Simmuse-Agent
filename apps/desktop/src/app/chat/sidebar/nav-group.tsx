import { useStore } from '@nanostores/react'
import { useMemo } from 'react'

import { Codicon } from '@/components/ui/codicon'
import { ContextMenu, ContextMenuContent, ContextMenuTrigger } from '@/components/ui/context-menu'
import { KbdGroup } from '@/components/ui/kbd'
import {
  SidebarGroup,
  SidebarGroupContent,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem
} from '@/components/ui/sidebar'
import { TipKeybindLabel } from '@/components/ui/tooltip'
import { useContributions } from '@/contrib/react/use-contributions'
import { useI18n } from '@/i18n'
import { comboTokens } from '@/lib/keybinds/combo'
import { cn } from '@/lib/utils'
import { recordAction } from '@/store/desktop-metrics'
import { $interfaceMode, shownInMode } from '@/store/interface-mode'
import { $bindings } from '@/store/keybinds'
import { $newChatProfile } from '@/store/profile'
import { openRouteTile } from '@/store/route-tiles'
import { applySidebarNavPrefs, SIDEBAR_NAV_PREFS_AREA } from '@/store/sidebar-nav'

import {
  type AppView,
  ARTIFACTS_ROUTE,
  CAPABILITIES_ROUTE,
  CRON_ROUTE,
  MESSAGING_ROUTE,
  SIDEBAR_NAV_AREA,
  type SidebarNavContribution
} from '../../routes'
import type { SidebarNavItem } from '../../types'
import { type NewSessionSplitHandler, startNewSessionDrag } from '../new-session-drag'

import { CONTEXT_SPLIT_KIT, SplitSubmenu } from './split-submenu'
import { SidebarStudioSection } from './studio-section'

// A row's `tier` is the one mode it belongs to (Simple keeps the setup rows,
// Advanced adds the readouts); the list filters once, nothing is passed down.
const SIDEBAR_NAV: SidebarNavItem[] = [
  {
    id: 'new-session',
    label: '',
    icon: props => <Codicon name="robot" {...props} />,
    action: 'new-session',
    keybindActionId: 'session.new'
  },
  {
    id: 'capabilities',
    label: '',
    icon: props => <Codicon name="symbol-misc" {...props} />,
    route: CAPABILITIES_ROUTE,
    keybindActionId: 'nav.capabilities'
  },
  {
    id: 'messaging',
    label: '',
    icon: props => <Codicon name="comment" {...props} />,
    route: MESSAGING_ROUTE,
    keybindActionId: 'nav.messaging',
    // Chat-app connections (Telegram, Discord, ...) are beyond what an individual's first session needs.
    tier: 'advanced'
  },
  // Artifacts holds the saved reports and drafts, so Simple keeps it. Scheduled jobs are an
  // outcome of running Saju Rai the developer way and rest in Advanced.
  {
    id: 'artifacts',
    label: '',
    icon: props => <Codicon name="files" {...props} />,
    route: ARTIFACTS_ROUTE,
    keybindActionId: 'nav.artifacts'
  },
  {
    id: 'cron',
    label: '',
    icon: props => <Codicon name="watch" {...props} />,
    route: CRON_ROUTE,
    keybindActionId: 'nav.cron',
    tier: 'advanced'
  }
]

/** Built-in rows light up for their own view; contributed rows at their own route. */
const VIEW_BY_NAV_ID: Record<string, AppView> = {
  artifacts: 'artifacts',
  capabilities: 'capabilities',
  cron: 'cron',
  messaging: 'messaging'
}

function isNavActive(item: SidebarNavItem, currentView: AppView, pathname: string): boolean {
  return (
    VIEW_BY_NAV_ID[item.id] === currentView ||
    (currentView === 'extension' && Boolean(item.route) && pathname === item.route)
  )
}

/** The nav rows after contributions, interface mode and plugin preferences. */
function useSidebarNavItems(): SidebarNavItem[] {
  // Contributed nav rows (plugins pairing a page with a sidebar entry) render
  // below the built-ins with the same chrome; active = at their route.
  const navContributions = useContributions(SIDEBAR_NAV_AREA)

  const contributedNav = useMemo<SidebarNavItem[]>(
    () =>
      navContributions.flatMap(c => {
        const data = c.data as Partial<SidebarNavContribution> | undefined

        if (!data?.path?.startsWith('/') || !data.label) {
          return []
        }

        const codicon = data.codicon || 'plug'

        return [
          {
            id: c.id,
            label: data.label,
            icon: (props: { className?: string }) => <Codicon name={codicon} {...props} />,
            route: data.path,
            tier: data.tier
          }
        ]
      }),
    [navContributions]
  )

  const interfaceMode = useStore($interfaceMode)

  // Nav preferences (`sidebarNav.prefs` contributions): a plugin may hide rows
  // or re-order them. Merged here, at render, from the registry — so the
  // preference never mutates the default list, and a plugin's disable/reload
  // disposes its contribution and the rows come straight back.
  const navPrefs = useContributions(SIDEBAR_NAV_PREFS_AREA)

  const navItems = useMemo(
    () => applySidebarNavPrefs([...SIDEBAR_NAV, ...contributedNav].filter(shownInMode(interfaceMode)), navPrefs),
    [contributedNav, interfaceMode, navPrefs]
  )

  return navItems
}

/** Shared nav-row chrome (top nav + Studio entries).
 *  no-drag: these rows sit directly under the titlebar's
 *  [-webkit-app-region:drag] strips (app-shell.tsx), with only 6px of
 *  clearance. Drag regions win hit-testing over DOM (pointer-events can't
 *  override), and on Linux/WSLg the resolved region has been observed to
 *  swallow clicks on the top rows. Same carve-out as USER_BUBBLE_BASE_CLASS in
 *  thread.tsx. The active accent bar is a transform/opacity-only ::before so
 *  selection never relayouts. */
export function navRowClass(active: boolean, interactive = true): string {
  return cn(
    'relative flex h-7 w-full justify-start gap-2 rounded-lg border border-transparent px-2 text-left text-[0.8125rem] font-medium text-(--ui-text-secondary) transition-colors duration-100 ease-out [-webkit-app-region:no-drag] hover:bg-(--ui-control-hover-background) hover:text-foreground hover:transition-none',
    'before:pointer-events-none before:absolute before:inset-y-1.5 before:left-0 before:w-0.5 before:origin-center before:scale-y-0 before:rounded-full before:bg-primary before:opacity-0 before:transition-[transform,opacity] before:duration-200 before:ease-(--ease-out-expo)',
    active &&
      'border-(--ui-stroke-tertiary) bg-(--ui-control-active-background) text-foreground shadow-none before:scale-y-100 before:opacity-100 hover:border-(--ui-stroke-tertiary)!',
    !interactive && 'cursor-default hover:border-transparent hover:bg-transparent hover:text-inherit'
  )
}

interface SidebarNavGroupProps {
  currentView: AppView
  newSessionKbdFlash: boolean
  onNavigate: (item: SidebarNavItem) => void
  onNewSessionSplit: NewSessionSplitHandler
  pathname: string
}

/** The sidebar's top nav: New session + page rows. Extracted from the sidebar
 *  facade so the Studio section can sit beside it without growing that file. */
export function SidebarNavGroup({
  currentView,
  newSessionKbdFlash,
  onNavigate,
  onNewSessionSplit,
  pathname
}: SidebarNavGroupProps) {
  const { t } = useI18n()
  const s = t.sidebar
  const items = useSidebarNavItems()
  const newSessionCombo = useStore($bindings)['session.new']?.[0]
  const newSessionKbd = newSessionCombo ? comboTokens(newSessionCombo) : []

  return (
    <>
      <SidebarGroup className="shrink-0 p-0 pb-2 pt-[calc(var(--titlebar-height)+0.375rem)]">
        <SidebarGroupContent>
          <SidebarMenu className="gap-px">
            {items.map(item => {
              const isInteractive = Boolean(item.action) || Boolean(item.route)

              const active = isNavActive(item, currentView, pathname)

              const isNewSession = item.id === 'new-session'

              const button = (
                <SidebarMenuButton
                  aria-disabled={!isInteractive}
                  className={navRowClass(active, isInteractive)}
                  // A tip anchored to the label points at the end of the
                  // word; the row is what it's actually about.
                  data-tip-region=""
                  onClick={() => {
                    // A plain new session lands in whatever profile the live
                    // gateway is on (= the active switcher context). null →
                    // no swap. The switcher header is the single place to
                    // change which profile that is.
                    if (isNewSession) {
                      $newChatProfile.set(null)
                    }

                    if (item.keybindActionId) {
                      recordAction(item.keybindActionId, 'click')
                    }

                    onNavigate(item)
                  }}
                  onPointerDown={event => {
                    // The "New session" row is a drag source too: drag it onto
                    // a chat zone's tab strip / edge / center to create the
                    // session exactly there (stack / split). The pointer drag
                    // session owns the gesture — a sub-threshold release falls
                    // through to the onClick above (ordinary new session), and
                    // an engaged drag suppresses that click so it never
                    // double-creates. The create callback sets $newChatProfile
                    // itself (the suppressed click can't), so a dragged new
                    // session lands in the same profile a click would.
                    if (!isNewSession) {
                      return
                    }

                    startNewSessionDrag(placement => {
                      $newChatProfile.set(null)
                      onNewSessionSplit(placement.dir, { anchor: placement.anchor, before: placement.before })
                    }, event)
                  }}
                  tooltip={
                    item.keybindActionId
                      ? {
                          children: (
                            <TipKeybindLabel actionId={item.keybindActionId} text={s.nav[item.id] ?? item.label} />
                          )
                        }
                      : (s.nav[item.id] ?? item.label)
                  }
                  type="button"
                >
                  <item.icon className="size-4 shrink-0 text-[color-mix(in_srgb,currentColor_72%,transparent)]" />
                  {/* Shrink-to-fit, not flex-1: the label carries the row's
                    `data-tour` handle, and anything anchored to it should
                    land at the end of the WORD, not out at the sidebar's
                    edge. Still truncates — `min-w-0` lets it shrink past
                    its content when the rail is narrow — and the trailing
                    chip's `ml-auto` was already doing the pushing that
                    `flex-1` looked like it was for.
                    Its own `sidebar-nav-` namespace: the overlay nav owns
                    `nav-<id>`, and both are on screen with Settings open. */}
                  <span className="min-w-0 truncate" data-tip-arrow-only="" data-tour={`sidebar-nav-${item.id}`}>
                    {s.nav[item.id] ?? item.label}
                  </span>
                  {isNewSession && (
                    <KbdGroup
                      className={cn('ml-auto opacity-55', newSessionKbdFlash && 'opacity-100!')}
                      keys={newSessionKbd}
                      size="sm"
                    />
                  )}
                </SidebarMenuButton>
              )

              // New session + route-backed pages can open in a split —
              // right-click for the directional "Open in split" submenu.
              return (
                <SidebarMenuItem key={item.id}>
                  {isNewSession || item.route ? (
                    <ContextMenu>
                      <ContextMenuTrigger asChild>{button}</ContextMenuTrigger>
                      <ContextMenuContent aria-label={s.nav[item.id] ?? item.label}>
                        <SplitSubmenu
                          kit={CONTEXT_SPLIT_KIT}
                          label={s.row.openInSplit}
                          onSplit={dir => {
                            if (isNewSession) {
                              onNewSessionSplit(dir)
                            } else if (item.route) {
                              openRouteTile(item.route, dir)
                            }
                          }}
                        />
                      </ContextMenuContent>
                    </ContextMenu>
                  ) : (
                    button
                  )}
                </SidebarMenuItem>
              )
            })}
          </SidebarMenu>
        </SidebarGroupContent>
      </SidebarGroup>
      <SidebarStudioSection currentView={currentView} onNavigate={onNavigate} pathname={pathname} />
    </>
  )
}
