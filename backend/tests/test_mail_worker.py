from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from threading import Event
from unittest.mock import MagicMock

import pytest
from conftest import login
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_organizer_applications import pending

from app.models import Notification


def queued(client):
    app_id, _, _, headers = pending(client)
    client.post(
        f"/api/applications/{app_id}/decision",
        json={"status": "APPROVED", "comment": "Добро пожаловать"},
        headers=headers,
    )
    with Session(client.app.state.engine) as db:
        item = db.scalar(select(Notification))
        return item.id


def settings():
    from app.mail_worker import MailSettings

    return MailSettings(
        host="smtp.example.com",
        port=465,
        mode="ssl",
        username="sender@example.com",
        password="private-password",
        sender="sender@example.com",
        origin="http://localhost:8080",
    )


def test_delivery_retries_without_losing_notification_or_logging_secrets(client, monkeypatch):
    from app import mail_worker

    notification_id = queued(client)
    sent = []

    def fail(message, config):
        raise OSError("private-password recipient@example.com")

    monkeypatch.setattr(mail_worker, "send_message", fail)
    now = datetime.now(UTC) + timedelta(seconds=1)
    assert mail_worker.deliver_one(client.app.state.engine, settings(), now=now)
    with Session(client.app.state.engine) as db:
        item = db.get(Notification, notification_id)
        assert item.sent_at is None
        assert item.attempts == 1
        assert item.last_error == "OSError"
    monkeypatch.setattr(mail_worker, "send_message", lambda message, config: sent.append(message))
    assert not mail_worker.deliver_one(client.app.state.engine, settings(), now=now)
    login(client)
    client.post(f"/api/notifications/{notification_id}/read", headers=login(client))
    assert mail_worker.deliver_one(
        client.app.state.engine, settings(), now=now + timedelta(hours=1)
    )
    assert len(sent) == 1
    assert sent[0]["To"] == "volunteer@example.com"
    assert "http://localhost:8080/projects/" in sent[0].get_content()
    assert "Добро пожаловать" in sent[0].get_content()
    assert not mail_worker.deliver_one(
        client.app.state.engine, settings(), now=now + timedelta(hours=2)
    )
    with Session(client.app.state.engine) as db:
        item = db.get(Notification, notification_id)
        assert item.sent_at is not None
        assert item.attempts == 2
        assert item.last_error == ""


def test_smtp_ssl_and_stable_message_id(client, monkeypatch):
    from app import mail_worker

    queued(client)
    smtp = MagicMock()
    connection = smtp.return_value.__enter__.return_value
    connection.send_message.return_value = {}
    monkeypatch.setattr(mail_worker.smtplib, "SMTP_SSL", smtp)
    with Session(client.app.state.engine) as db:
        item = db.scalar(select(Notification))
        first = mail_worker.build_message(item, settings())
        second = mail_worker.build_message(item, settings())
    assert first["Message-ID"] == second["Message-ID"]
    mail_worker.send_message(first, settings())
    smtp.assert_called_once()
    connection.login.assert_called_once_with("sender@example.com", "private-password")
    connection.send_message.assert_called_once_with(first)
    connection.starttls.assert_not_called()


def test_settings_require_configuration_and_validate_tls(monkeypatch):

    from app.mail_worker import MailSettings

    monkeypatch.delenv("SMTP_HOST", raising=False)
    with pytest.raises(ValueError, match="SMTP_HOST"):
        MailSettings.from_env()
    monkeypatch.setenv("SMTP_HOST", "smtp.mail.ru")
    monkeypatch.setenv("SMTP_FROM", "sender@mail.ru")
    monkeypatch.setenv("SMTP_MODE", "invalid")
    with pytest.raises(ValueError, match="SMTP_MODE"):
        MailSettings.from_env()


@pytest.mark.parametrize("mode", ["starttls", "none"])
def test_smtp_modes_and_recipient_refusal(mode, monkeypatch):
    from email.message import EmailMessage

    from app import mail_worker

    smtp = MagicMock()
    connection = smtp.return_value.__enter__.return_value
    connection.send_message.return_value = {}
    monkeypatch.setattr(mail_worker.smtplib, "SMTP", smtp)
    mail_worker.send_message(EmailMessage(), replace(settings(), mode=mode))
    assert connection.starttls.call_count == (1 if mode == "starttls" else 0)
    connection.send_message.return_value = {"v@example.com": (550, b"refused")}
    with pytest.raises(mail_worker.smtplib.SMTPRecipientsRefused):
        mail_worker.send_message(EmailMessage(), replace(settings(), mode=mode))


def test_two_workers_do_not_deliver_same_locked_notification(client, monkeypatch):
    from app import mail_worker

    if client.app.state.engine.dialect.name != "postgresql":
        pytest.skip("Concurrent delivery requires PostgreSQL SKIP LOCKED")
    queued(client)
    sending, release = Event(), Event()
    messages = []

    def slow_send(message, config):
        messages.append(message)
        sending.set()
        assert release.wait(timeout=10)

    monkeypatch.setattr(mail_worker, "send_message", slow_send)
    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(mail_worker.deliver_one, client.app.state.engine, settings())
        try:
            assert sending.wait(timeout=5)
            second = executor.submit(mail_worker.deliver_one, client.app.state.engine, settings())
            assert second.result(timeout=5) is False
        finally:
            release.set()
        assert first.result(timeout=5)
    assert len(messages) == 1
