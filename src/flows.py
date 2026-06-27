"""Deterministic conversation flow tree.

Every node maps a button payload ID → response config:
  - text:    message body to send
  - buttons: list of (label, payload_id) for the next interactive reply
  - feature: which feature this node belongs to (for lead tracking)

Terminal nodes (Level 3) always end with Book Demo / Call Us CTAs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from config import settings

from synthetic_data import (
    RFID_DEMO,
    RFID_SAVINGS,
    ATTENDANCE_REPORT_SAMPLE,
    ATTENDANCE_LOW_ALERT,
    PARENT_NOTIFY_SMS,
    PARENT_DAILY_SUMMARY,
    FEE_STRUCTURE_SAMPLE,
    FEE_INSTALLMENT_PLAN,
    FEE_RECEIPT_SAMPLE,
    FEE_ONLINE_PAYMENT,
    FEE_PENDING_REMINDER,
    FEE_COLLECTION_REPORT,
    PTC_PROGRESS_REPORT,
    PTC_PERFORMANCE_ALERT,
    PTC_MEETING_INVITE,
    PTC_MEETING_REMINDER,
    PTC_CHAT_SAMPLE,
    PTC_BROADCAST_SAMPLE,
)


# ── Data structures ──────────────────────────────────────────
@dataclass
class FlowNode:
    """A single node in the conversation tree."""

    text: str
    buttons: list[tuple[str, str]] = field(default_factory=list)
    feature: Optional[str] = None
    is_terminal: bool = False  # if True, CTA buttons are appended
    is_flow: bool = False      # if True, it triggers a WhatsApp Flow message


# ── CTA Buttons (appended to every terminal node) ────────────
CTA_BUTTONS: list[tuple[str, str]] = [
    ("📅 Book a Demo", "cta_book_demo"),
    ("📞 Call 9866777110", "cta_call_us"),
]

# CTA response nodes
CTA_BOOK_DEMO_NODE = FlowNode(
    text=(
        "🎉 *Awesome! Let's book your free demo!*\n\n"
        "Click the button below to choose your preferred date and time."
    ),
    feature="cta",
    is_flow=True,
)

CTA_CALL_US_NODE = FlowNode(
    text=(
        "📞 *We'd love to hear from you!*\n\n"
        f"Call us now: *{settings.admin_phone}*\n"
        "⏰ Available: Mon–Sat, 9 AM – 7 PM\n\n"
        "👤 Ask for: *Mr. Praveen* (Product Demo Specialist)\n\n"
        "Or WhatsApp us right here — just type your query! 💬"
    ),
    feature="cta",
)


# ═══════════════════════════════════════════════════════════════
#                    FLOW TREE DEFINITION
# ═══════════════════════════════════════════════════════════════

FLOW_TREE: dict[str, FlowNode] = {
    # ──────────────────────────────────────────────────────────
    #  LEVEL 1 — Feature Entry Points (from marketing template)
    # ──────────────────────────────────────────────────────────
    "feature_attendance": FlowNode(
        text=(
            "📋 *Attendance Management*\n\n"
            "Say goodbye to manual roll calls! Our system supports:\n\n"
            "• 📡 RFID & biometric auto-attendance\n"
            "• 📊 Real-time reports & analytics\n"
            "• 📱 Instant parent notifications\n\n"
            "What would you like to explore?"
        ),
        buttons=[
            ("📡 RFID Attendance", "att_rfid"),
            ("📊 Reports & Analytics", "att_reports"),
            ("📱 Parent Notifications", "att_notify"),
        ],
        feature="attendance",
    ),
    "feature_fees": FlowNode(
        text=(
            "💰 *Fee Management*\n\n"
            "Simplify your entire fee lifecycle:\n\n"
            "• 🏗️ Customizable fee structures per class\n"
            "• 🧾 Digital receipts — WhatsApp + Email\n"
            "• ⏰ Automated payment reminders\n\n"
            "What interests you most?"
        ),
        buttons=[
            ("🏗️ Fee Structures", "fees_structure"),
            ("🧾 Digital Receipts", "fees_receipt"),
            ("⏰ Fee Reminders", "fees_reminder"),
        ],
        feature="fees",
    ),
    "feature_ptc": FlowNode(
        text=(
            "👨‍👩‍👧 *Parent-Teacher Collaboration*\n\n"
            "Bridge the gap between school & home:\n\n"
            "• 📊 Live student progress updates\n"
            "• 📅 Smart PTM scheduling\n"
            "• 💬 Secure teacher-parent messaging\n\n"
            "What would you like to see?"
        ),
        buttons=[
            ("📊 Progress Updates", "ptc_progress"),
            ("📅 PTM Scheduling", "ptc_meetings"),
            ("💬 Direct Messaging", "ptc_messaging"),
        ],
        feature="parent_teacher",
    ),

    # ──────────────────────────────────────────────────────────
    #  LEVEL 2 — Sub-features
    # ──────────────────────────────────────────────────────────

    # --- Attendance L2 ---
    "att_rfid": FlowNode(
        text=(
            "📡 *RFID Automated Attendance*\n\n"
            "Students tap their ID cards at the gate — attendance marked in *under 1 second*.\n\n"
            "✅ No proxy possible\n"
            "✅ Works offline too\n"
            "✅ Integrates with your existing ID cards\n\n"
            "See it in action:"
        ),
        buttons=[
            ("📋 Live Scan Demo", "att_rfid_demo"),
            ("⏱️ Time Savings Report", "att_rfid_savings"),
        ],
        feature="attendance",
    ),
    "att_reports": FlowNode(
        text=(
            "📊 *Attendance Reports & Analytics*\n\n"
            "Auto-generated reports at class, section & school level.\n\n"
            "• Daily / Weekly / Monthly views\n"
            "• Student-wise trend analysis\n"
            "• Auto-flag students below 80%\n\n"
            "Choose a sample:"
        ),
        buttons=[
            ("📄 Monthly Report", "att_reports_sample"),
            ("🚨 Low Attendance Alert", "att_reports_alerts"),
        ],
        feature="attendance",
    ),
    "att_notify": FlowNode(
        text=(
            "📱 *Instant Parent Notifications*\n\n"
            "Parents get real-time updates the moment attendance is marked.\n\n"
            "• Absent alerts within 5 minutes\n"
            "• Daily check-in / check-out summary\n"
            "• WhatsApp, SMS & App push\n\n"
            "See samples:"
        ),
        buttons=[
            ("📩 Absent Alert Sample", "att_notify_sms"),
            ("📋 Daily Summary", "att_notify_daily"),
        ],
        feature="attendance",
    ),

    # --- Fee Management L2 ---
    "fees_structure": FlowNode(
        text=(
            "🏗️ *Flexible Fee Structures*\n\n"
            "Configure fees by class, category, or individual student.\n\n"
            "• Multiple fee components\n"
            "• Sibling & merit discounts\n"
            "• Installment plans\n\n"
            "See examples:"
        ),
        buttons=[
            ("📋 Fee Structure Table", "fees_structure_sample"),
            ("📅 Installment Plans", "fees_structure_install"),
        ],
        feature="fees",
    ),
    "fees_receipt": FlowNode(
        text=(
            "🧾 *Digital Fee Receipts*\n\n"
            "Instant, professional receipts delivered via WhatsApp & Email.\n\n"
            "• Auto-generated with school branding\n"
            "• Online payment integration\n"
            "• Downloadable PDF\n\n"
            "Check these out:"
        ),
        buttons=[
            ("🧾 Sample Receipt", "fees_receipt_sample"),
            ("💳 Online Payment Flow", "fees_receipt_online"),
        ],
        feature="fees",
    ),
    "fees_reminder": FlowNode(
        text=(
            "⏰ *Automated Fee Reminders*\n\n"
            "Never chase parents for fees again.\n\n"
            "• Multi-stage reminders (7 days, 3 days, due date)\n"
            "• Overdue escalation to principal\n"
            "• Collection tracking dashboard\n\n"
            "See how it works:"
        ),
        buttons=[
            ("📩 Reminder Sample", "fees_reminder_pending"),
            ("📊 Collection Report", "fees_reminder_report"),
        ],
        feature="fees",
    ),

    # --- Parent-Teacher Collaboration L2 ---
    "ptc_progress": FlowNode(
        text=(
            "📊 *Student Progress Updates*\n\n"
            "Parents see academic performance in real time.\n\n"
            "• Subject-wise scores & grades\n"
            "• Comparison with class average\n"
            "• Auto-alerts for performance drops\n\n"
            "View samples:"
        ),
        buttons=[
            ("📊 Progress Card", "ptc_progress_report"),
            ("🔔 Performance Alert", "ptc_progress_alerts"),
        ],
        feature="parent_teacher",
    ),
    "ptc_meetings": FlowNode(
        text=(
            "📅 *Smart PTM Scheduling*\n\n"
            "No more paper circulars! Digital invites with slot booking.\n\n"
            "• Parents book preferred time slots\n"
            "• Auto-reminders before meeting\n"
            "• No-show tracking\n\n"
            "See in action:"
        ),
        buttons=[
            ("📩 PTM Invite", "ptc_meetings_invite"),
            ("⏰ Meeting Reminder", "ptc_meetings_remind"),
        ],
        feature="parent_teacher",
    ),
    "ptc_messaging": FlowNode(
        text=(
            "💬 *Secure Teacher-Parent Chat*\n\n"
            "Direct communication without sharing personal numbers.\n\n"
            "• Private & encrypted\n"
            "• School can moderate if needed\n"
            "• Broadcast to all parents at once\n\n"
            "See samples:"
        ),
        buttons=[
            ("💬 Chat Sample", "ptc_messaging_sample"),
            ("📢 Broadcast Sample", "ptc_messaging_broadcast"),
        ],
        feature="parent_teacher",
    ),

    # ──────────────────────────────────────────────────────────
    #  LEVEL 3 — Terminal Nodes (Synthetic Data + CTA)
    # ──────────────────────────────────────────────────────────

    # --- Attendance L3 ---
    "att_rfid_demo": FlowNode(
        text=RFID_DEMO, feature="attendance", is_terminal=True
    ),
    "att_rfid_savings": FlowNode(
        text=RFID_SAVINGS, feature="attendance", is_terminal=True
    ),
    "att_reports_sample": FlowNode(
        text=ATTENDANCE_REPORT_SAMPLE, feature="attendance", is_terminal=True
    ),
    "att_reports_alerts": FlowNode(
        text=ATTENDANCE_LOW_ALERT, feature="attendance", is_terminal=True
    ),
    "att_notify_sms": FlowNode(
        text=PARENT_NOTIFY_SMS, feature="attendance", is_terminal=True
    ),
    "att_notify_daily": FlowNode(
        text=PARENT_DAILY_SUMMARY, feature="attendance", is_terminal=True
    ),

    # --- Fee Management L3 ---
    "fees_structure_sample": FlowNode(
        text=FEE_STRUCTURE_SAMPLE, feature="fees", is_terminal=True
    ),
    "fees_structure_install": FlowNode(
        text=FEE_INSTALLMENT_PLAN, feature="fees", is_terminal=True
    ),
    "fees_receipt_sample": FlowNode(
        text=FEE_RECEIPT_SAMPLE, feature="fees", is_terminal=True
    ),
    "fees_receipt_online": FlowNode(
        text=FEE_ONLINE_PAYMENT, feature="fees", is_terminal=True
    ),
    "fees_reminder_pending": FlowNode(
        text=FEE_PENDING_REMINDER, feature="fees", is_terminal=True
    ),
    "fees_reminder_report": FlowNode(
        text=FEE_COLLECTION_REPORT, feature="fees", is_terminal=True
    ),

    # --- Parent-Teacher Collaboration L3 ---
    "ptc_progress_report": FlowNode(
        text=PTC_PROGRESS_REPORT, feature="parent_teacher", is_terminal=True
    ),
    "ptc_progress_alerts": FlowNode(
        text=PTC_PERFORMANCE_ALERT, feature="parent_teacher", is_terminal=True
    ),
    "ptc_meetings_invite": FlowNode(
        text=PTC_MEETING_INVITE, feature="parent_teacher", is_terminal=True
    ),
    "ptc_meetings_remind": FlowNode(
        text=PTC_MEETING_REMINDER, feature="parent_teacher", is_terminal=True
    ),
    "ptc_messaging_sample": FlowNode(
        text=PTC_CHAT_SAMPLE, feature="parent_teacher", is_terminal=True
    ),
    "ptc_messaging_broadcast": FlowNode(
        text=PTC_BROADCAST_SAMPLE, feature="parent_teacher", is_terminal=True
    ),

    # ──────────────────────────────────────────────────────────
    #  CTA Nodes
    # ──────────────────────────────────────────────────────────
    "cta_book_demo": CTA_BOOK_DEMO_NODE,
    "cta_call_us": CTA_CALL_US_NODE,
}


def get_node(button_id: str) -> FlowNode | None:
    """Look up a flow node by button payload ID."""
    return FLOW_TREE.get(button_id)


def get_buttons_for_node(node: FlowNode) -> list[tuple[str, str]]:
    """Return the buttons to render. Terminal nodes get CTA buttons."""
    if node.is_terminal:
        return CTA_BUTTONS
    return node.buttons
