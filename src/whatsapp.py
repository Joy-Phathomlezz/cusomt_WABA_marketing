"""WhatsApp Cloud API client — send messages via Meta Graph API."""

from __future__ import annotations

import logging
from typing import Any

# pyrefly: ignore [missing-import]
import httpx

from config import settings

logger = logging.getLogger(__name__)

# Reusable async HTTP client
_client: httpx.AsyncClient | None = None


async def get_client() -> httpx.AsyncClient:
    """Lazy-init a shared httpx async client."""
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=30.0)
    return _client


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.wa_access_token}",
        "Content-Type": "application/json",
    }


async def _send(payload: dict[str, Any]) -> dict:
    """POST a message payload to the WhatsApp Cloud API."""
    client = await get_client()
    url = f"{settings.wa_api_base}/messages"
    try:
        resp = await client.post(url, json=payload, headers=_headers())
        resp.raise_for_status()
        data = resp.json()
        logger.info("Message sent: %s", data)
        return data
    except httpx.HTTPStatusError as exc:
        logger.error("WA API error %s: %s", exc.response.status_code, exc.response.text)
        raise
    except httpx.RequestError as exc:
        logger.error("WA API request failed: %s", exc)
        raise


# ── Public API ───────────────────────────────────────────────

async def send_text(to: str, body: str) -> dict:
    """Send a plain text message."""
    return await _send({
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "text",
        "text": {"preview_url": False, "body": body},
    })


async def send_interactive_buttons(
    to: str,
    body: str,
    buttons: list[tuple[str, str]],
    header: str | None = None,
    footer: str | None = None,
) -> dict:
    """Send an interactive message with up to 3 reply buttons.

    Args:
        to: recipient phone (with country code)
        body: message body text
        buttons: list of (label, payload_id) — max 3
        header: optional header text
        footer: optional footer text
    """
    action_buttons = [
        {
            "type": "reply",
            "reply": {"id": pid, "title": label[:20]},  # WA limit: 20 chars
        }
        for label, pid in buttons[:3]  # WA limit: max 3 buttons
    ]

    interactive: dict[str, Any] = {
        "type": "button",
        "body": {"text": body},
        "action": {"buttons": action_buttons},
    }
    if header:
        interactive["header"] = {"type": "text", "text": header}
    if footer:
        interactive["footer"] = {"text": footer}

    return await _send({
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "interactive",
        "interactive": interactive,
    })


async def send_template(to: str, template_name: str, language_code: str = "en") -> dict:
    """Send a pre-approved template message."""
    return await _send({
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": language_code}
        }
    })


async def send_flow_button(
    to: str,
    body: str,
    flow_id: str,
    flow_cta: str = "Book Demo",
    header: str | None = None,
    footer: str | None = None,
) -> dict:
    """Send an interactive message containing a WhatsApp Flow button."""
    interactive: dict[str, Any] = {
        "type": "flow",
        "body": {"text": body},
        "action": {
            "name": "flow",
            "parameters": {
                "flow_message_version": "3",
                "flow_token": "demo_flow_token",
                "flow_id": flow_id,
                "flow_cta": flow_cta,
                "flow_action": "navigate",
                "flow_action_payload": {
                    "screen": "BOOK_DEMO_SCREEN"
                }
            }
        }
    }
    if header:
        interactive["header"] = {"type": "text", "text": header}
    if footer:
        interactive["footer"] = {"text": footer}

    return await _send({
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "interactive",
        "interactive": interactive,
    })


async def mark_as_read(message_id: str) -> None:
    """Mark an incoming message as read (blue ticks)."""
    try:
        client = await get_client()
        url = f"{settings.wa_api_base}/messages"
        await client.post(
            url,
            json={
                "messaging_product": "whatsapp",
                "status": "read",
                "message_id": message_id,
            },
            headers=_headers(),
        )
    except Exception:
        logger.warning("Failed to mark message %s as read", message_id, exc_info=True)
