// Dev-only screenshot harness for the redesign (not part of any build). Renders
// the REAL shell components (sidebar nav + Studio section, Studio placeholder,
// Home, command palette chrome, onboarding) inside the real providers, without
// needing the Electron bridge or a gateway. Serve with `vite` from apps/desktop
// and open /scripts/redesign-preview/index.html?view=studio|home|palette|onboarding.
import '../../src/styles.css'

import { QueryClientProvider } from '@tanstack/react-query'
import { StrictMode, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router'

import { SidebarNavGroup } from '../../src/app/chat/sidebar/nav-group'
import { SidebarStudioSection } from '../../src/app/chat/sidebar/studio-section'
import { HUD_HEADING, HUD_POSITION, HUD_SURFACE, HUD_TEXT } from '../../src/app/floating-hud'
import { STUDIO_PAGES } from '../../src/app/studio/pages'
import { StudioPlaceholder } from '../../src/app/studio/placeholder'
import { Home } from '../../src/components/chat/home'
import { DesktopOnboardingOverlay } from '../../src/components/onboarding'
import { Codicon } from '../../src/components/ui/codicon'
import { Command, CommandGroup, CommandInput, CommandItem, CommandList } from '../../src/components/ui/command'
import { EmptyState } from '../../src/components/ui/empty-state'
import { Kbd } from '../../src/components/ui/kbd'
import { Sidebar, SidebarContent, SidebarProvider } from '../../src/components/ui/sidebar'
import { RootTooltipProvider } from '../../src/components/ui/tooltip'
import { ProfileI18nProvider as I18nProvider } from '../../src/i18n/profile-provider'
import { queryClient } from '../../src/lib/query-client'
import { $desktopOnboarding } from '../../src/store/onboarding'
import { $sessions } from '../../src/store/session'
import { ThemeProvider, useTheme } from '../../src/themes/context'

const params = new URLSearchParams(window.location.search)
const view = params.get('view') ?? 'studio'
const active = params.get('active') ?? 'youtube'
const mode = params.get('mode') === 'light' ? 'light' : 'dark'

function ModeSetter() {
  const { setMode, setTheme } = useTheme()

  // The default Simmuse skin is black in both modes by design (simmuse-theme.test.ts),
  // so the light shots use GitHub, a skin with a true light palette.
  useEffect(() => {
    setMode(mode)

    if (mode === 'light') {
      setTheme('github')
    }
  }, [setMode, setTheme])

  return null
}

const NAV = [
  { id: 'new-session', action: 'new-session' as const, label: 'New session', icon: (p: { className?: string }) => <Codicon name="robot" {...p} /> },
  {
    id: 'capabilities',
    label: 'Capabilities',
    icon: (p: { className?: string }) => <Codicon name="symbol-misc" {...p} />,
    route: '/capabilities'
  },
  {
    id: 'messaging',
    label: 'Messaging',
    icon: (p: { className?: string }) => <Codicon name="comment" {...p} />,
    route: '/messaging'
  },
  {
    id: 'artifacts',
    label: 'Artifacts',
    icon: (p: { className?: string }) => <Codicon name="files" {...p} />,
    route: '/artifacts'
  }
]

const SESSIONS = [
  ['Quarterly launch plan', '2m'],
  ['Refactor billing webhook', '1h'],
  ['Research: voice agent latency', '3h'],
  ['Draft: YouTube channel brief', '1d'],
  ['Triage inbox', '2d']
]

function MockSidebar({ current }: { current: string }) {
  const page = STUDIO_PAGES.find(p => p.id === current)

  return (
    <SidebarProvider className="h-full min-h-0 w-auto">
      <Sidebar
        className="relative h-full w-59 border-r border-(--sidebar-edge-border) bg-(--ui-sidebar-surface-background)"
        collapsible="none"
      >
        <SidebarContent className="gap-0 overflow-hidden bg-transparent px-2.5">
          <div style={{ ['--titlebar-height' as string]: '34px' }}>
            <SidebarNavGroup
              currentView={page ? 'extension' : 'chat'}
              items={NAV}
              newSessionKbd={['Ctrl', 'N']}
              newSessionKbdFlash={false}
              onNavigate={() => undefined}
              onNewSessionSplit={() => undefined}
              pathname={page?.path ?? '/'}
            />
          </div>
          <SidebarStudioSection
            currentView={page ? 'extension' : 'chat'}
            onNavigate={() => undefined}
            pathname={page?.path ?? '/'}
          />
          <div className="type-eyebrow px-2 pt-1 pb-1 text-(--ui-text-tertiary)">Sessions</div>
          <ul className="m-0 grid list-none gap-px p-0">
            {SESSIONS.map(([title, age], i) => (
              <li
                className="flex h-7 items-center justify-between rounded-lg px-2 text-[0.8125rem] text-(--ui-text-secondary) data-[on]:bg-(--ui-control-active-background) data-[on]:text-foreground"
                data-on={i === 0 && !page ? '' : undefined}
                key={title}
              >
                <span className="truncate">{title}</span>
                <span className="shrink-0 text-xs text-(--ui-text-quaternary)">{age}</span>
              </li>
            ))}
          </ul>
        </SidebarContent>
      </Sidebar>
    </SidebarProvider>
  )
}

function Titlebar() {
  return (
    <div className="flex h-8.5 shrink-0 items-center gap-2 border-b border-(--ui-stroke-tertiary) px-3 text-xs text-(--ui-text-tertiary)">
      <span className="size-2.5 rounded-full bg-[#ff5f57]" />
      <span className="size-2.5 rounded-full bg-[#febc2e]" />
      <span className="size-2.5 rounded-full bg-[#28c840]" />
      <span className="ml-3 font-medium text-(--ui-text-secondary)">Saju Rai</span>
    </div>
  )
}

function Palette() {
  const rows: Array<[string, string, string?]> = [
    ['New session', 'robot', 'Ctrl N'],
    ['Studio: YouTube', 'play-circle'],
    ['Studio: Voice Agents', 'mic'],
    ['Open settings', 'settings-gear', 'Ctrl ,']
  ]

  return (
    <div className="relative h-full">
      <div className={`${HUD_POSITION} ${HUD_SURFACE} w-[min(34rem,calc(100vw-2rem))] overflow-hidden`}>
        <Command className="bg-transparent" shouldFilter={false} value="Studio: YouTube">
          <CommandInput className={HUD_TEXT} placeholder="Search commands, sessions, settings…" />
          <CommandList className="max-h-[min(20rem,56vh)]">
            <CommandGroup className={HUD_HEADING} heading="Suggested">
              {rows.map(([label, icon, keys]) => (
                <CommandItem className="gap-2 px-2 py-1" key={label} value={label}>
                  <Codicon className="text-(--ui-text-tertiary)" name={icon} />
                  <span className={HUD_TEXT}>{label}</span>
                  {keys && (
                    <span className="ml-auto">
                      <Kbd>{keys}</Kbd>
                    </span>
                  )}
                </CommandItem>
              ))}
            </CommandGroup>
          </CommandList>
        </Command>
      </div>
    </div>
  )
}

function Main() {
  if (view === 'home') {
    return (
      <div className="h-full overflow-auto">
        <Home />
      </div>
    )
  }

  if (view === 'empty') {
    return (
      <EmptyState
        action={
          <button className="rounded-lg bg-(--ui-control-active-background) px-3 py-1.5 text-xs font-medium" type="button">
            New session
          </button>
        }
        description="Sessions you start will show up here, ready to pick back up."
        icon={<Codicon name="history" size="1.125rem" />}
        title="Nothing here yet"
      />
    )
  }

  if (view === 'palette') {
    return <Palette />
  }

  const page = STUDIO_PAGES.find(p => p.id === active) ?? STUDIO_PAGES[0]

  return <StudioPlaceholder onBack={() => undefined} page={page} />
}

function App() {
  if (view === 'onboarding') {
    $desktopOnboarding.set({ ...$desktopOnboarding.get(), configured: true, firstRunSkipped: false, manual: true })

    return <DesktopOnboardingOverlay enabled onCompleted={() => undefined} requestGateway={() => Promise.reject()} />
  }

  return (
    <div className="flex h-screen flex-col bg-background text-foreground">
      <Titlebar />
      <div className="flex min-h-0 flex-1">
        <MockSidebar current={view === 'studio' ? active : ''} />
        <main className="min-w-0 flex-1 bg-(--ui-chat-surface-background)">
          <Main />
        </main>
      </div>
    </div>
  )
}

$sessions.set([])

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <I18nProvider>
        <ThemeProvider>
          <ModeSetter />
          <RootTooltipProvider>
            <MemoryRouter>
              <App />
            </MemoryRouter>
          </RootTooltipProvider>
        </ThemeProvider>
      </I18nProvider>
    </QueryClientProvider>
  </StrictMode>
)
