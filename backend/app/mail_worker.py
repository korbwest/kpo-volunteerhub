"""Deliver persistent notifications through SMTP; run separately from the API."""

import logging
import os
import smtplib
import ssl
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime
from urllib.parse import urlsplit

from sqlalchemy import URL, create_engine, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.application_services import as_utc
from app.models import Notification

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MailSettings:
    host: str
    port: int
    mode: str
    username: str
    password: str = field(repr=False)
    sender: str
    origin: str
    timeout: int = 15

    @classmethod
    def from_env(cls):
        host = os.environ.get("SMTP_HOST", "").strip()
        sender = os.environ.get("SMTP_FROM", "").strip()
        mode = os.environ.get("SMTP_MODE", "ssl").lower()
        if not host:
            raise ValueError("Set SMTP_HOST before starting the mail worker")
        if mode not in {"ssl", "starttls", "none"}:
            raise ValueError("SMTP_MODE must be ssl, starttls or none")
        if not sender or "@" not in sender or any(c in sender for c in "\r\n"):
            raise ValueError("Set SMTP_FROM to the sender email address")
        username = os.environ.get("SMTP_USERNAME", "").strip()
        password = os.environ.get("SMTP_PASSWORD", "")
        if username and not password:
            raise ValueError("Set SMTP_PASSWORD for authenticated SMTP")
        origin = os.environ.get("APP_ORIGIN", "http://localhost:8080").rstrip("/")
        parsed = urlsplit(origin)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username:
            raise ValueError("APP_ORIGIN must be an HTTP(S) application URL")
        try:
            port = int(os.environ.get("SMTP_PORT", "465"))
            timeout = int(os.environ.get("SMTP_TIMEOUT", "15"))
        except ValueError:
            raise ValueError("SMTP_PORT and SMTP_TIMEOUT must be integers") from None
        if not 1 <= port <= 65535 or not 1 <= timeout <= 60:
            raise ValueError("Invalid SMTP_PORT or SMTP_TIMEOUT range")
        return cls(host, port, mode, username, password, sender, origin, timeout)


def build_message(notification: Notification, config: MailSettings) -> EmailMessage:
    message = EmailMessage()
    message["From"] = config.sender
    message["To"] = notification.email
    message["Subject"] = notification.title
    message["Date"] = format_datetime(as_utc(notification.created_at))
    message["Message-ID"] = (
        f"<volunteerhub-notification-{notification.id}@{config.sender.rsplit('@', 1)[1]}>"
    )
    message.set_content(
        f"{notification.body}\n\nКарточка проекта: "
        f"{config.origin}/projects/{notification.project_id}"
        f"\nЛичный кабинет: {config.origin}/profile\n"
    )
    return message


def send_message(message: EmailMessage, config: MailSettings):
    kwargs = {"host": config.host, "port": config.port, "timeout": config.timeout}
    if config.mode == "ssl":
        connection = smtplib.SMTP_SSL(**kwargs, context=ssl.create_default_context())
    else:
        connection = smtplib.SMTP(**kwargs)
    with connection as smtp:
        if config.mode == "starttls":
            smtp.starttls(context=ssl.create_default_context())
        if config.username:
            smtp.login(config.username, config.password)
        refused = smtp.send_message(message)
        if refused:
            raise smtplib.SMTPRecipientsRefused(refused)


def deliver_one(engine, config: MailSettings, *, now: datetime | None = None) -> bool:
    now = now or datetime.now(UTC)
    with Session(engine) as db:
        notification = db.scalar(
            select(Notification)
            .where(Notification.sent_at.is_(None), Notification.next_attempt_at <= now)
            .order_by(Notification.next_attempt_at, Notification.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if notification is None:
            return False
        notification.attempts += 1
        try:
            send_message(build_message(notification, config), config)
        except (OSError, smtplib.SMTPException, ValueError) as error:
            # SMTP exception text can contain addresses, server responses or credentials.
            notification.last_error = type(error).__name__
            notification.next_attempt_at = now + timedelta(
                seconds=min(3600, 30 * 2 ** min(notification.attempts - 1, 7))
            )
            logger.warning(
                "Email delivery failed for notification %s (%s)",
                notification.id,
                notification.last_error,
            )
        else:
            notification.sent_at = now
            notification.last_error = ""
        db.commit()
        return True


def main():
    logging.basicConfig(level=logging.INFO)
    config = MailSettings.from_env()
    url = os.environ.get("DATABASE_URL") or URL.create(
        "postgresql+psycopg",
        username=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        host=os.environ["DB_HOST"],
        database=os.environ["DB_NAME"],
    )
    engine = create_engine(url, pool_pre_ping=True)
    try:
        while True:
            try:
                if deliver_one(engine, config):
                    continue
            except SQLAlchemyError:
                logger.error("Database unavailable; email delivery will retry")
            time.sleep(5)
    except KeyboardInterrupt:
        pass
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
