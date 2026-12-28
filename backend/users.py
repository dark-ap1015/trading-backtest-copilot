"""Run the waitlist from a terminal.

    python -m backend.users waiting
    python -m backend.users approve name@example.com
    python -m backend.users delete name@example.com
    python -m backend.users test-email you@example.com

Approving sends an email when GMAIL_ADDRESS and GMAIL_APP_PASSWORD are set. Deleting sends nothing.
"""

import argparse
import sys

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.accounts import approve, delete_account, has_running_test, waiting
from backend.auth import get_user_by_email
from backend.db import SessionLocal
from backend.mail import send, send_approved
from backend.models import Backtest, Run
from backend.settings import settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m backend.users", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("waiting", help="list the accounts waiting for approval")
    commands.add_parser("approve", help="let an account run tests").add_argument("email", nargs="+")
    commands.add_parser("delete", help="permanently delete one account and its data").add_argument("email")
    commands.add_parser("test-email", help="check that email sending works").add_argument("email")
    args = parser.parse_args(argv)

    if args.command == "test-email":
        return _test_email(args.email)

    with SessionLocal() as db:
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
