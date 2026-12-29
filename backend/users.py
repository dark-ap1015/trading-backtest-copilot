"""Manage accounts from a terminal.

    python -m backend.users create you@example.com    (asks for the password, hidden)
    python -m backend.users waiting
    python -m backend.users approve name@example.com
    python -m backend.users delete name@example.com
    python -m backend.users test-email you@example.com

Approving sends an email when GMAIL_ADDRESS and GMAIL_APP_PASSWORD are set. Deleting sends nothing.
"""

import argparse
import getpass
import sys
import warnings

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.accounts import approve, delete_account, has_running_test, waiting
from backend.auth import NormalizedEmail, create_user, get_user_by_email
from backend.db import SessionLocal
from backend.mail import send, send_approved
from backend.models import Backtest, Run, User
from backend.settings import settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m backend.users", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("create", help="make an approved account, even with sign-ups closed").add_argument("email")
    commands.add_parser("waiting", help="list the accounts waiting for approval")
    commands.add_parser("approve", help="let an account run tests").add_argument("email", nargs="+")
    commands.add_parser("delete", help="permanently delete one account and its data").add_argument("email")
    commands.add_parser("test-email", help="check that email sending works").add_argument("email")
    args, extra = parser.parse_known_args(argv)
    if extra and args.command == "create":
        # Never repeat what was typed: it is probably a password.
        print("Give only the email address. You'll be asked for the password, so it isn't saved in your shell history.")
        print("If you just typed a password there, choose a different one.")
        return 2
    if extra:
        parser.error(f"unrecognized arguments: {' '.join(extra)}")

    if args.command == "test-email":
        return _test_email(args.email)

    with SessionLocal() as db:
        if args.command == "create":
            return _create(db, args.email)
        if args.command == "waiting":
            people = waiting(db)
            for user in people:
                print(f"{user.created_at:%Y-%m-%d}  {user.email}")
            print(f"{len(people)} waiting")
            return 0
        if args.command == "delete":
            return _delete(db, args.email)
        missing = False
        for email in args.email:
            user = get_user_by_email(db, email)
            if user is None:
                print(f"No account for {email}")
                missing = True
            elif user.approved:
                print(f"{user.email} is already approved")
            else:
                print(f"{user.email}  signed up {user.created_at:%Y-%m-%d}")
                if _confirmed("Approve this account?"):
                    approve(db, user.email)
                    print(f"Approved {user.email}")
                    _tell(user.email)
                else:
                    print(f"Not approved: {user.email}")
        return 1 if missing else 0


def _create(db: Session, email: str) -> int:
    try:
        email = TypeAdapter(NormalizedEmail).validate_python(email)
    except ValidationError:
        print("That isn't an email address.")  # not repeated, in case it was a password
        return 1
    if get_user_by_email(db, email):
        print(f"There is already an account for {email}")
        return 1
    if settings.private_use_data and db.scalar(select(func.count()).select_from(User)):
        print("PRIVATE_USE_DATA is on, which allows exactly one account. No account was made.")
        return 1
    password = _new_password()
    if password is None:
        return 1
    create_user(db, email, password, approved=True)
    print(f"Created {email}")
    return 0


def _new_password() -> str | None:
    """Typed twice without being shown. Refused if the terminal can't hide it."""
    if not sys.stdin.isatty():
        print("Run this in a terminal, so the password can be typed privately.")
        return None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("Password (at least 10 characters): ")
            again = getpass.getpass("Type it again: ")
    except (getpass.GetPassWarning, EOFError, KeyboardInterrupt):
        print("\nThe password couldn't be read privately. No account was made.")
        return None
    if password != again:
        print("The two passwords don't match. No account was made.")
    elif not 10 <= len(password) <= 200:
        print("Use 10 to 200 characters. No account was made.")
    else:
        return password
    return None


def _tell(email: str) -> None:
    if not settings.email_enabled:
        print("Email isn't set up here, so tell them yourself.")
    elif send_approved(email):
        print("Email sent.")
    else:
        print("The email could not be sent, so tell them yourself. The account is still approved.")


def _test_email(email: str) -> int:
    if not settings.email_enabled:
        print("Set GMAIL_ADDRESS and GMAIL_APP_PASSWORD in .env first.")
        return 1
    if send(email, "Test email", "If you can read this, email sending works."):
        print(f"Sent to {email}. Check the inbox and the spam folder.")
        return 0
    print("Not sent. Check the address and the app password, and that 2-Step Verification is on.")
    return 1


def _delete(db: Session, email: str) -> int:
    user = get_user_by_email(db, email)
    if user is None:
        print(f"No account for {email}")
        return 1
    tests = db.scalar(select(func.count()).select_from(Run).where(Run.user_id == user.id))
    old = db.scalar(select(func.count()).select_from(Backtest).where(Backtest.user_id == user.id))
    status = "approved" if user.approved else "waiting"
    print(f"{user.email}  signed up {user.created_at:%Y-%m-%d}, {status}, {tests} tests, {old} old backtests")
    if has_running_test(db, user):
        print("A test is still running. Try again when it has finished. Nothing was deleted.")
        return 1
    if not _confirmed("Permanently delete this account and its data? This can't be undone."):
        print(f"Not deleted: {user.email}")
        return 0
    address = user.email
    delete_account(db, user)
    print(f"Deleted {address}")
    return 0


def _confirmed(question: str) -> bool:
    try:
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:  # nobody there to answer
        return False


if __name__ == "__main__":
    sys.exit(main())
