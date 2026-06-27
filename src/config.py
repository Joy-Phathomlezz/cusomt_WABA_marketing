"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
# pyrefly: ignore [missing-import]
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    """Immutable settings bag – read once at startup."""

    # WhatsApp Cloud API
    wa_api_version: str = os.getenv("WHATSAPP_API_VERSION", "v21.0")
    wa_phone_number_id: str = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
    wa_access_token: str = os.getenv("WHATSAPP_ACCESS_TOKEN", "")
    wa_verify_token: str = os.getenv("WHATSAPP_VERIFY_TOKEN", "")

    # Business
    business_name: str = os.getenv("BUSINESS_NAME")

    # Admin & Mail Settings
    admin_api_token: str = os.getenv("ADMIN_API_TOKEN", "super_secret_token_123")
    admin_phone: str = os.getenv("ADMIN_PHONE", "9866777110")
    admin_email: str = os.getenv("ADMIN_EMAIL", "admin@school.demo")
    smtp_server: str = os.getenv("SMTP_SERVER", "smtp.gmail.com")
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
    smtp_username: str = os.getenv("SMTP_USERNAME", "")
    smtp_password: str = os.getenv("SMTP_PASSWORD", "")

    # Database
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./leads.db")

    @property
    def wa_api_base(self) -> str:
        return f"https://graph.facebook.com/{self.wa_api_version}/{self.wa_phone_number_id}"


settings = Settings()
