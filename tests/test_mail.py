import smtplib
import ssl

import pytest

from backend import mail, users
from backend.rate_limit import signup_emails
from backend.settings import settings
from tests.test_runs_api import sign_up

PASSWORD = "long enough password"


class FakeGmail:
    """Stands in for smtplib.SMTP_SSL. Nothing leaves the computer."""

    def __init__(self):
        self.sent, self.logins, self.fail = [], [], False

    def __call__(self, host, port, **kwargs):
        assert (host, port) == ("smtp.gmail.com", 465)
        context = kwargs["context"]  # the certificate is always checked, with certificates to check it against
        assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname and context.get_ca_certs()
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def login(self, address, password):
        if self.fail:
            raise smtplib.SMTPAuthenticationError(535, b"bad password for new@example.com")
        self.logins.append((address, password))

    def send_message(self, message):
        self.sent.append(message)


@pytest.fixture
def gmail(monkeypatch):
    fake = FakeGmail()
    monkeypatch.setattr(mail.smtplib, "SMTP_SSL", fake)
    monkeypatch.setattr(settings, "gmail_address", "sender@example.com")
    monkeypatch.setattr(settings, "gmail_app_password", "abcd efgh ijkl mnop")
    monkeypatch.setattr(settings, "app_url", "https://app.example.com/")
    monkeypatch.setattr(settings, "signups", "waitlist")
    return fake


def test_signing_up_and_being_approved_each_send_one_email(client, gmail, monkeypatch, capsys):
    sign_up(client, "new@example.com")
    assert client.get("/auth/me").json()["email_updates"] is True
    [waiting] = gmail.sent
    assert waiting["To"] == "new@example.com" and "waitlist" in waiting["Subject"]
    assert gmail.logins == [("sender@example.com", "abcdefghijklmnop")]

    monkeypatch.setattr("builtins.input", lambda question: "y")
    users.main(["approve", "new@example.com"])
    users.main(["approve", "new@example.com"])  # already approved: no second email
    assert len(gmail.sent) == 2
    assert "https://app.example.com/login" in gmail.sent[1].get_content()
    assert "Email sent." in capsys.readouterr().out


def test_saying_no_and_deleting_send_nothing(client, gmail, monkeypatch):
    sign_up(client, "new@example.com")
    gmail.sent.clear()
    monkeypatch.setattr("builtins.input", lambda question: "n")
    users.main(["approve", "new@example.com"])
    monkeypatch.setattr("builtins.input", lambda question: "y")
    users.main(["delete", "new@example.com"])
    assert gmail.sent == []


def test_a_failed_email_stops_neither_sign_up_nor_approval(client, gmail, monkeypatch, capsys, caplog):
    gmail.fail = True
    sign_up(client, "new@example.com")
    monkeypatch.setattr("builtins.input", lambda question: "y")
    assert users.main(["approve", "new@example.com"]) == 0
    assert client.get("/auth/me").json()["approved"] is True
    assert "could not be sent" in capsys.readouterr().out
    assert "new@example.com" not in caplog.text and "abcd" not in caplog.text


def test_no_email_without_a_waitlist_or_without_setup(client, gmail, monkeypatch):
    monkeypatch.setattr(settings, "signups", "open")
    sign_up(client, "open@example.com")
    monkeypatch.setattr(settings, "signups", "waitlist")
    monkeypatch.setattr(settings, "gmail_app_password", "")
    sign_up(client, "quiet@example.com")
    assert client.get("/auth/me").json()["email_updates"] is False
    assert gmail.sent == []


def test_sign_up_emails_are_capped_for_the_day(client, gmail, monkeypatch):
    monkeypatch.setattr(signup_emails, "limit", 1)
    sign_up(client, "one@example.com")
    sign_up(client, "two@example.com")
    assert [m["To"] for m in gmail.sent] == ["one@example.com"]


def test_the_test_email_command(gmail, monkeypatch, capsys):
    assert users.main(["test-email", "me@example.com"]) == 0
    assert gmail.sent[0]["To"] == "me@example.com"
    monkeypatch.setattr(settings, "gmail_address", "")
    assert users.main(["test-email", "me@example.com"]) == 1
