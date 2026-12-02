# Saju Rai CLI Reference

Live sources when anything looks stale: `sajurai --help`, `hermes <command> --help`,
https://ssajvinder-alt.github.io/Simmuse-Agent/docs/reference/cli-commands

### Global Flags

```
hermes [flags] [command]        (no subcommand = interactive chat)

  --version, -V             Show version
  -z, --oneshot PROMPT      One-shot: print ONLY the final response (for scripts/pipes)
  -m MODEL  --provider P    Model/provider override for this invocation
  -t, --toolsets LIST       Comma-separated toolsets for this invocation
  --resume, -r SESSION      Resume session by ID or title
  --continue, -c [NAME]     Resume by name, or most recent session
  --worktree, -w            Isolated git worktree mode (parallel agents)
  --skills, -s SKILL        Preload skills (comma-separate or repeat)
  --profile, -p NAME        Use a named profile
  --yolo                    Skip dangerous command approval
  --tui / --cli             Force the Ink TUI / classic REPL
  --ignore-rules            Skip AGENTS.md/SOUL.md/memory/skill injection
  --safe-mode               Disable ALL customizations (troubleshooting)
  --pass-session-id         Include session ID in system prompt
```

### Chat

```
sajurai chat [flags]
  -q, --query TEXT          Single query, non-interactive
  --image PATH              Attach a local image to a single query
  -Q, --quiet               Suppress banner, spinner, tool previews
  --checkpoints             Enable filesystem checkpoints (/rollback)
  --max-turns N             Cap tool-calling iterations
  --source TAG              Session source tag (default: cli)
```
(plus the global flags above)

### Configuration

```
sajurai setup [section]      Wizard (model|tts|terminal|gateway|tools|agent)
sajurai model                Interactive model/provider picker
sajurai fallback [add|remove|list]  Fallback provider chain
sajurai config [show|edit|get|set|unset|path|env-path|check|migrate]
sajurai login / logout       OAuth sign-in / clear stored auth
sajurai doctor [--fix]       Check dependencies and config
sajurai status [--full]      Component summary (--full: every section)
```

### Tools & Skills

```
sajurai tools [list|enable NAME|disable NAME]   Per-platform toolsets (curses UI with no args)

sajurai skills list|browse|search QUERY|inspect ID
sajurai skills install ID    Hub identifier OR a direct https://…/SKILL.md URL
sajurai skills config        Enable/disable skills per platform
sajurai skills check|update|uninstall|publish PATH
sajurai skills tap add REPO  Add a GitHub repo as a skill source
sajurai bundles              Skill bundles (one /<name> alias loads several skills)
```

### MCP Servers

```
sajurai mcp add NAME (--url or --command) | remove | list | test NAME
sajurai mcp catalog | install NAME     Curated catalog install
sajurai mcp configure NAME             Toggle tool selection
sajurai mcp-serve                      Run Saju Rai as an MCP server (mcp-serve plugin)
```
Details (transport, tool discovery, catalog): `references/native-mcp.md`.

### Gateway (Messaging Platforms)

```
sajurai gateway run|install|start|stop|restart|status|setup
```

20+ platforms: Telegram, Discord, Slack, WhatsApp (Baileys + Business Cloud API), iMessage (Photon — `sajurai photon setup`), Signal, Email, SMS, Matrix, Mattermost, Teams, LINE, SimpleX, ntfy, Google Chat, Home Assistant, DingTalk, Feishu, WeCom, Weixin, API Server, Webhooks. Open WebUI connects via the API Server adapter. Most adapters ship under `plugins/platforms/`.
Docs: https://ssajvinder-alt.github.io/Simmuse-Agent/docs/user-guide/messaging/

### Sessions

```
sajurai sessions list|browse|rename ID TITLE|delete ID|export OUT|prune|stats
```

### Cron / Webhooks

```
sajurai cron list|create SCHED|edit ID|pause|resume|run ID|remove|status
    Schedules: '30m', 'every 2h', '0 9 * * *', ISO timestamp
sajurai webhook subscribe NAME|list|remove NAME|test NAME
```
Webhook payloads/routes: `references/webhooks.md`.

### Profiles

```
sajurai profile list|create NAME (--clone|--clone-all|--clone-from)|use|show|delete
sajurai profile rename A B | alias NAME | export NAME | import FILE
sajurai profile migrate-identity A B   Retry a completed rename's session/routing identity migration
```

### Credentials & Pools

```
sajurai auth                 Interactive credential manager
sajurai auth add [PROVIDER]  Add OAuth or API-key credential (nous, openai-codex, qwen-oauth, …)
sajurai auth list|remove P IDX|reset PROVIDER|status
```
Multiple credentials per provider form a pool that rotates automatically and skips exhausted keys.

### Other

```
sajurai desktop / gui        Native desktop app
sajurai dashboard            Web admin panel + embedded chat (--stop / --status)
sajurai proxy                OpenAI-compatible local proxy backed by an OAuth provider
sajurai portal               Quick setup / sign in via Nous Portal
sajurai kanban <verb>        Multi-agent work-queue board
sajurai project              Named multi-folder workspaces
sajurai skin list|use|set    Switch/tweak skins (see references/themes.md)
sajurai pets <verb>          Pet mascots (see references/petdex.md)
sajurai memory setup|status|off|reset   Memory provider
sajurai secrets bitwarden|onepassword   External secret stores
sajurai moa                  Mixture-of-Agents slots
sajurai hooks / security / backup / import / checkpoints / console
sajurai logs [-f] [errors]   View agent/error logs
sajurai send                 One-off message through a gateway platform
sajurai pairing / plugins / insights / journey / computer-use
sajurai acp                  ACP server (IDE integration)
sajurai completion bash|zsh|fish
sajurai update / uninstall
```

Plugin- and provider-supplied subcommands (e.g. `sajurai photon setup`) only appear once their plugin is installed/active. Importing from OpenClaw, Claude Code, Codex CLI or Cursor (`sajurai import-agent <agent>`, plus the older `sajurai claw migrate|cleanup`) comes from the `agent-importers` plugin; a fresh `sajurai setup` that finds one of those agents offers to install it.

### Where to Find Things

| Looking for... | Location |
|---|---|
| Config options | `sajurai config edit` · [Configuration docs](https://ssajvinder-alt.github.io/Simmuse-Agent/docs/user-guide/configuration) |
| Tools / toolsets | `sajurai tools list` · [Tools reference](https://ssajvinder-alt.github.io/Simmuse-Agent/docs/reference/tools-reference) |
| Skills catalog | `sajurai skills browse` · [Skills catalog](https://ssajvinder-alt.github.io/Simmuse-Agent/docs/reference/skills-catalog) |
| Provider setup | `sajurai model` · [Providers guide](https://ssajvinder-alt.github.io/Simmuse-Agent/docs/integrations/providers) |
| Env variables | `sajurai config env-path` · [Env vars reference](https://ssajvinder-alt.github.io/Simmuse-Agent/docs/reference/environment-variables) |
| Gateway logs | `~/.hermes/logs/gateway.log` (or `sajurai logs`) |
| Sessions | `sajurai sessions browse` (reads state.db) |
