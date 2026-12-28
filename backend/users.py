"""Run the waitlist from a terminal.

    python -m backend.users waiting
    python -m backend.users approve name@example.com
"""

import argparse
import sys

from backend.accounts import approve, waiting
from backend.db import SessionLocal


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m backend.users", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("waiting", help="list the accounts waiting for approval")
    commands.add_parser("approve", help="let an account run tests").add_argument("email", nargs="+")
    args = parser.parse_args(argv)

    with SessionLocal() as db:
        if args.command == "waiting":
            people = waiting(db)
            for user in people:
                print(f"{user.created_at:%Y-%m-%d}  {user.email}")
            print(f"{len(people)} waiting")
            return 0
        missing = [email for email in args.email if not approve(db, email)]
        for email in args.email:
            print(f"No account for {email}" if email in missing else f"Approved {email}")
        return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
