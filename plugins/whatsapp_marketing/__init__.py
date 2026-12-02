"""whatsapp-marketing plugin: consent-first WhatsApp marketing over the official Cloud API.

Registers the drafting/analytics tool, the CLI, and the webhook observer that feeds delivery
receipts, replies and opt-outs into the marketing store. The dashboard API
(``dashboard/plugin_api.py``) serves the desktop Studio screens.
"""

from __future__ import annotations

from plugins.whatsapp_marketing import tools


def register(ctx) -> None:
    from gateway.platforms.whatsapp_common import register_webhook_observer
    from plugins.whatsapp_marketing import cli, webhook

    ctx.register_tool(name="whatsapp_marketing", toolset="whatsapp_marketing", schema=tools.SCHEMA,
                      handler=tools.handle, check_fn=tools.check_requirements, emoji="📣")
    ctx.register_cli_command(name="whatsapp-marketing", help="WhatsApp marketing: contacts, campaigns, templates",
                             setup_fn=cli.register_cli, handler_fn=cli.wm_command,
                             description="Consent-first WhatsApp marketing over the official Business Cloud API.")
    register_webhook_observer(webhook.observer)
