"""FastAPI application — WhatsApp webhook for school ERP marketing bot.

Endpoints:
    GET  /webhook  — WhatsApp verification challenge
    POST /webhook  — Incoming message / button-click handler
    GET  /leads    — View collected leads (admin)
    GET  /health   — Health check
"""

from __future__ import annotations

import json
import logging
import re
import smtplib
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import List
from zoneinfo import ZoneInfo

# pyrefly: ignore [missing-import]
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request, Header, status
# pyrefly: ignore [missing-import]
from fastapi.responses import JSONResponse, PlainTextResponse
# pyrefly: ignore [missing-import]
from pydantic import BaseModel, field_validator
# pyrefly: ignore [missing-import]
from sqlalchemy.orm import Session

from config import settings
from database import AdminLog, CampaignContact, Lead, get_db, get_or_create_lead, init_db
from flows import get_buttons_for_node, get_node
from scheduler import start_scheduler, stop_scheduler
from whatsapp import mark_as_read, send_flow_button, send_interactive_buttons, send_template, send_text

# ── Logging ──────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(levelname)-7s │ %(name)s │ %(message)s",
)
logger = logging.getLogger("botbot")


# ── Lifespan ─────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Startup / shutdown hooks."""
    logger.info("Initializing database …")
    init_db()
    logger.info("Database ready. Starting scheduler...")
    start_scheduler()
    logger.info("Bot is live! 🚀")
    yield
    logger.info("Shutting down …")
    stop_scheduler()


app = FastAPI(
    title="PrayagEdu WhatsApp Marketing Bot",
    version="1.0.0",
    lifespan=lifespan,
)


# ── Health ───────────────────────────────────────────────────
@app.get("/health")
async def health():
    return {"status": "ok", "bot": settings.business_name}


# ── Utils ────────────────────────────────────────────────────
def verify_admin(x_api_token: str = Header(..., alias="X-API-Token")):
    if x_api_token != settings.admin_api_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API Token")
    return x_api_token

def to_ist_readable(dt: datetime | None) -> str | None:
    """Convert UTC datetime to readable IST string."""
    if not dt:
        return None
    ist = dt.astimezone(ZoneInfo("Asia/Kolkata"))
    return ist.strftime("%d %b %Y, %I:%M %p")


# ── Mailer ───────────────────────────────────────────────────
def send_demo_email_sync(phone: str, data: dict) -> None:
    """Send SMTP email synchronously. Wrapped for BackgroundTasks."""
    if not settings.smtp_server or not settings.smtp_username:
        logger.warning("SMTP not configured. Skipping email for %s.", phone)
        return

    try:
        msg = EmailMessage()
        msg["Subject"] = f"New Demo Request - {settings.business_name}"
        msg["From"] = settings.smtp_username
        msg["To"] = settings.admin_email

        # UPDATED: Keys match Flow JSON properties exactly
        date = data.get("demo_date", "N/A")
        time = data.get("demo_time", "N/A")
        school = data.get("school_name", "N/A")

        body = (
            f"New demo request received!\n\n"
            f"Phone: {phone}\n"
            f"School Name: {school}\n"
            f"Preferred Date: {date}\n"
            f"Preferred Time: {time}\n"
        )
        msg.set_content(body)

        with smtplib.SMTP(settings.smtp_server, settings.smtp_port) as server:
            server.starttls()
            server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(msg)

        logger.info("Demo email sent successfully to %s", settings.admin_email)
    except Exception as e:
        logger.error("Failed to send demo email: %s", e)


# ═══════════════════════════════════════════════════════════════
#  WEBHOOK — Verification (GET)
# ═══════════════════════════════════════════════════════════════
@app.get("/webhook")
async def verify_webhook(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
    hub_challenge: str = Query(None, alias="hub.challenge"),
):
    """WhatsApp webhook verification handshake."""
    if hub_mode == "subscribe" and hub_verify_token == settings.wa_verify_token:
        logger.info("Webhook verified ✅")
        return PlainTextResponse(content=hub_challenge, status_code=200)

    logger.warning("Webhook verification failed ❌ (token mismatch)")
    return PlainTextResponse(content="Forbidden", status_code=403)


# ═══════════════════════════════════════════════════════════════
#  WEBHOOK — Incoming Messages (POST)
# ═══════════════════════════════════════════════════════════════
@app.post("/webhook")
async def handle_webhook(
    request: Request,
    bg_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """Process incoming WhatsApp messages and button clicks."""
    body = await request.json()

    entry = body.get("entry", [])
    if not entry:
        return JSONResponse({"status": "no_entry"}, status_code=200)

    for e in entry:
        for change in e.get("changes", []):
            value = change.get("value", {})
            messages = value.get("messages", [])
            contacts = value.get("contacts", [])

            for msg in messages:
                phone = msg.get("from", "")
                message_id = msg.get("id", "")
                msg_type = msg.get("type", "")

                contact_name = None
                if contacts:
                    profile = contacts[0].get("profile", {})
                    contact_name = profile.get("name")

                await mark_as_read(message_id)

                lead = get_or_create_lead(db, phone)
                if contact_name and not lead.name:
                    lead.name = contact_name

                active_campaign = db.query(CampaignContact).filter(
                    CampaignContact.phone == phone,
                    CampaignContact.status == "active"
                ).first()
                if active_campaign:
                    active_campaign.status = "replied"
                    db.commit()

                # ── Route by message type ────────────────────
                if msg_type == "interactive":
                    interactive = msg.get("interactive", {})
                    i_type = interactive.get("type", "")

                    if i_type == "button_reply":
                        button_reply = interactive.get("button_reply", {})
                        button_id = button_reply.get("id", "")
                        logger.info("Button click from %s: %s", phone, button_id)
                        await _handle_button(db, lead, phone, button_id)
                    
                    elif i_type == "nfm_reply":
                        # WhatsApp Flow Submission
                        nfm_reply = interactive.get("nfm_reply", {})
                        resp_json_str = nfm_reply.get("response_json", "{}")
                        try:
                            flow_data = json.loads(resp_json_str)
                            logger.info("Flow submission from %s: %s", phone, flow_data)
                            
                            lead.append_interaction(f"flow_demo_submit:{resp_json_str}")
                            lead.lead_status = "demo_requested"
                            
                            # UPDATED: Checking for "school_name" parameter matching Flow JSON payload
                            if "school_name" in flow_data:
                                lead.name = flow_data["school_name"][:60]
                            db.commit()

                            await send_text(
                                phone,
                                "✅ *Demo Booking Received!*\n\nOur team will contact you soon. Thank you! 🙏"
                            )

                            bg_tasks.add_task(send_demo_email_sync, phone, flow_data)
                        except json.JSONDecodeError:
                            logger.error("Failed to parse flow response: %s", resp_json_str)

                elif msg_type == "button":
                    button = msg.get("button", {})
                    button_payload = button.get("payload", "")

                    logger.info("Template button from %s: %s", phone, button_payload)
                    payload_id = _map_template_button(button_payload)
                    if payload_id:
                        await _handle_button(db, lead, phone, payload_id)
                    else:
                        await _send_welcome(phone)

                elif msg_type == "text":
                    text_body = msg.get("text", {}).get("body", "").strip()
                    logger.info("Text from %s: %s", phone, text_body)
                    await _handle_text(db, lead, phone, text_body)

                else:
                    logger.info("Unhandled message type from %s: %s", phone, msg_type)

    return JSONResponse({"status": "ok"}, status_code=200)


# ═══════════════════════════════════════════════════════════════
#  Admin — Marketing Campaigns
# ═══════════════════════════════════════════════════════════════

class ContactCreate(BaseModel):
    template_name: str
    contact_list: List[str]

    @field_validator("contact_list")
    @classmethod
    def validate_phones(cls, v: List[str]) -> List[str]:
        for phone in v:
            if not re.match(r"^91\d{10}$", phone):
                raise ValueError(f"Phone number '{phone}' must start with 91 followed by 10 digits")
        return v


async def _send_instant_wave(phones: List[str], template_name: str) -> None:
    """Background task to send Wave 1 instantly."""
    for phone in phones:
        try:
            await send_template(phone, template_name)
            logger.info("Sent instant wave to %s", phone)
        except Exception as e:
            logger.error("Failed to send instant wave to %s: %s", phone, e)


@app.post("/add/contact", dependencies=[Depends(verify_admin)])
async def add_contact(
    contact: ContactCreate,
    bg_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """Add numbers to the campaign contacts list and trigger instant wave."""
    added_ids = []
    for phone in contact.contact_list:
        existing = db.query(CampaignContact).filter(
            CampaignContact.phone == phone,
            CampaignContact.template_name == contact.template_name,
            CampaignContact.status == "active"
        ).first()
        
        if existing:
            continue

        cc = CampaignContact(
            phone=phone,
            template_name=contact.template_name,
            current_wave=1,
            status="active",
            last_sent_at=datetime.now(timezone.utc),
            next_schedule_at=datetime.now(timezone.utc) + timedelta(days=15)
        )
        db.add(cc)
        added_ids.append(cc)

    db.commit()

    if added_ids:
        bg_tasks.add_task(_send_instant_wave, [cc.phone for cc in added_ids], contact.template_name)

        log = AdminLog(
            action="add_contacts_instant_wave",
            details=f"Added {len(added_ids)} contacts and triggered instant wave for template {contact.template_name}."
        )
        db.add(log)
        db.commit()

    return {"status": "ok", "added_count": len(added_ids)}


@app.get("/admin/contacts", dependencies=[Depends(verify_admin)])
async def list_contacts(db: Session = Depends(get_db)):
    """List all campaign contacts."""
    contacts = db.query(CampaignContact).all()
    return [{
        "id": c.id, "phone": c.phone, "template": c.template_name,
        "wave": c.current_wave, "status": c.status, "created_at": to_ist_readable(c.created_at),
        "last_sent_at": to_ist_readable(c.last_sent_at),
        "next_schedule_at": to_ist_readable(c.next_schedule_at)
    } for c in contacts]


@app.get("/admin/logs", dependencies=[Depends(verify_admin)])
async def list_admin_logs(db: Session = Depends(get_db)):
    """List all admin logs."""
    logs = db.query(AdminLog).order_by(AdminLog.created_at.desc()).all()
    return [{
        "id": l.id, "action": l.action, "details": l.details, "created_at": to_ist_readable(l.created_at)
    } for l in logs]


# ═══════════════════════════════════════════════════════════════
#  Internal Handlers
# ═══════════════════════════════════════════════════════════════

def _map_template_button(payload_text: str) -> str | None:
    """Map marketing template button text → flow tree button ID."""
    mapping = {
        "Attendance Tracking": "feature_attendance",
        "attendance tracking": "feature_attendance",
        "Fee Management": "feature_fees",
        "fee management": "feature_fees",
        "Parent-Teacher Collaboration": "feature_ptc",
        "parent-teacher collaboration": "feature_ptc",
        "Exam & Result Management": "feature_ptc",
    }
    return mapping.get(payload_text)


async def _handle_button(
    db: Session, lead: Lead, phone: str, button_id: str
) -> None:
    """Look up button_id in the flow tree and respond."""
    node = get_node(button_id)

    if node is None:
        try:
            await send_text(phone, "Sorry, I didn't understand that. Let me start over.")
            await _send_welcome(phone)
        except Exception:
            logger.warning("Failed to send fallback to %s", phone, exc_info=True)
        return

    lead.append_interaction(button_id)
    if node.feature and node.feature != "cta":
        lead.feature_interested = node.feature

    if button_id == "cta_book_demo":
        lead.lead_status = "demo_requested"
    elif button_id == "cta_call_us":
        lead.lead_status = "call_requested"

    db.commit()

    buttons = get_buttons_for_node(node)
    try:
        if node.is_flow:
            # UPDATED: Changed the placeholder to point to settings config
            await send_flow_button(
                to=phone,
                body=node.text,
                flow_id="2488482608231757",
                flow_cta="Book Demo",
                footer=f"Powered by {settings.business_name}"
            )
        elif buttons:
            await send_interactive_buttons(
                to=phone,
                body=node.text,
                buttons=buttons,
                footer=f"Powered by {settings.business_name}",
            )
        else:
            await send_text(phone, node.text)
    except Exception:
        logger.warning(
            "Failed to send WA message to %s (node=%s) — lead still saved",
            phone,
            button_id,
            exc_info=True,
        )


async def _handle_text(
    db: Session, lead: Lead, phone: str, text: str
) -> None:
    """Handle free-text messages."""
    if lead.lead_status == "demo_requested":
        lead.name = text.split(",")[0].strip() if "," in text else text[:60]
        lead.append_interaction(f"demo_details:{text[:200]}")
        db.commit()

        try:
            await send_text(
                phone,
                (
                    f"✅ *Demo Booking Received!*\n\n"
                    f"📝 Details: _{text}_\n\n"
                    f"Our team will contact you within 2 hours to confirm.\n"
                    f"Thank you for choosing *{settings.business_name}*! 🙏"
                ),
            )
        except Exception:
            logger.warning("Failed to send demo confirmation to %s", phone, exc_info=True)
        return

    try:
        await send_text(
            phone,
            "Thank you for your message. Please use the menu buttons to navigate, or select an option from a previous message."
        )
    except Exception:
        logger.warning("Failed to send graceful fallback to %s", phone, exc_info=True)


async def _send_welcome(phone: str) -> None:
    """Send the main welcome message with 3 feature buttons."""
    await send_interactive_buttons(
        to=phone,
        body=(
            f"👋 *Welcome to {settings.business_name}!*\n\n"
            "We help schools streamline their management with smart technology.\n\n"
            "Choose a feature to explore:"
        ),
        buttons=[
            ("📋 Attendance", "feature_attendance"),
            ("💰 Fee Management", "feature_fees"),
            ("👨‍👩‍👧 Parent-Teacher", "feature_ptc"),
        ],
        header=f"Welcome to {settings.business_name}",
        footer="Tap a button to learn more",
    )


# ═══════════════════════════════════════════════════════════════
#  Admin — View Leads
# ═══════════════════════════════════════════════════════════════
@app.get("/leads", dependencies=[Depends(verify_admin)])
async def list_leads(
    status: str | None = None,
    db: Session = Depends(get_db),
):
    """List all collected leads. Optionally filter by status."""
    query = db.query(Lead)
    if status:
        query = query.filter(Lead.lead_status == status)
    leads = query.order_by(Lead.created_at.desc()).all()

    return [
        {
            "id": l.id,
            "phone": l.phone,
            "name": l.name,
            "feature_interested": l.feature_interested,
            "deepest_interaction": l.deepest_interaction,
            "lead_status": l.lead_status,
            "conversation_log": l.conversation_log,
            "created_at": to_ist_readable(l.created_at),
            "updated_at": to_ist_readable(l.updated_at),
        }
        for l in leads
    ]