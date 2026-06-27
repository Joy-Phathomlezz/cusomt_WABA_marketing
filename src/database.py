"""SQLite database setup and Lead model."""

from __future__ import annotations

import json
from datetime import datetime, timezone

# pyrefly: ignore [missing-import]
from sqlalchemy import Column, DateTime, Integer, String, Text, create_engine, event
# pyrefly: ignore [missing-import]
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from config import settings

# ── Engine & Session ─────────────────────────────────────────────
engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False},
    echo=False,
)

# Enable WAL mode for better concurrent reads
@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_conn, _connection_record):
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

Base = declarative_base()


# ── Models ───────────────────────────────────────────────────────
class Lead(Base):
    """Stores every WhatsApp prospect interaction as a lead."""

    __tablename__ = "leads"

    id = Column(Integer, primary_key=True, autoincrement=True)
    phone = Column(String(20), nullable=False, index=True)
    name = Column(String(120), nullable=True)
    feature_interested = Column(String(60), nullable=True)
    deepest_interaction = Column(String(80), nullable=True)
    lead_status = Column(
        String(20), nullable=False, default="new"
    )  # new | demo_requested | call_requested
    conversation_log = Column(Text, nullable=False, default="[]")
    created_at = Column(
        DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # ── helpers ──────────────────────────────────────────────────
    def append_interaction(self, button_id: str) -> None:
        """Append a button interaction to the JSON conversation log."""
        log: list[str] = json.loads(self.conversation_log or "[]")
        log.append(button_id)
        self.conversation_log = json.dumps(log)
        self.deepest_interaction = button_id
        self.updated_at = datetime.now(timezone.utc)

    def __repr__(self) -> str:
        return f"<Lead {self.id} phone={self.phone} status={self.lead_status}>"


class CampaignContact(Base):
    """Stores contact numbers and their campaign status."""

    __tablename__ = "campaign_contacts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    phone = Column(String(20), nullable=False, index=True)
    template_name = Column(String(80), nullable=False)
    current_wave = Column(Integer, nullable=False, default=1)
    status = Column(String(20), nullable=False, default="active")  # active | completed | replied | failed
    created_at = Column(
        DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    last_sent_at = Column(DateTime, nullable=True)
    next_schedule_at = Column(DateTime, nullable=True)

    def __repr__(self) -> str:
        return f"<CampaignContact {self.id} phone={self.phone} wave={self.current_wave}>"


class AdminLog(Base):
    """Stores admin actions for auditing."""

    __tablename__ = "admin_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    action = Column(String(80), nullable=False)
    details = Column(Text, nullable=True)
    created_at = Column(
        DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    def __repr__(self) -> str:
        return f"<AdminLog {self.id} action={self.action}>"


# ── DB helpers ───────────────────────────────────────────────────
def init_db() -> None:
    """Create tables if they don't exist."""
    Base.metadata.create_all(bind=engine)


def get_db() -> Session:
    """Yield a database session (for FastAPI Depends)."""
    db = SessionLocal()
    try:
        yield db  # type: ignore[misc]
    finally:
        db.close()


def get_or_create_lead(db: Session, phone: str) -> Lead:
    """Fetch existing lead by phone or create a new one."""
    lead = db.query(Lead).filter(Lead.phone == phone).first()
    if lead is None:
        lead = Lead(phone=phone)
        db.add(lead)
        db.commit()
        db.refresh(lead)
    return lead
