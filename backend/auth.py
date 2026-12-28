from typing import Annotated

import bcrypt
from fastapi import Depends, HTTPException, Request
from pydantic import BeforeValidator, EmailStr
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models import User

# bcrypt only reads the first 72 bytes of a password.
_BCRYPT_MAX_BYTES = 72


def normalize_email(value: str) -> str:
    """Emails are stored trimmed and lowercase, so the unique index ignores case."""
    return value.strip().lower() if isinstance(value, str) else value


NormalizedEmail = Annotated[EmailStr, BeforeValidator(normalize_email)]


def _password_bytes(password: str) -> bytes:
    # Drops a character split at the limit. Existing hashes were made this way, so keep it.
    return password.encode("utf-8")[:_BCRYPT_MAX_BYTES].decode("utf-8", errors="ignore").encode("utf-8")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_password_bytes(password), bcrypt.gensalt()).decode("ascii")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(_password_bytes(plain_password), hashed_password.encode("ascii"))


_UNUSED_HASH = hash_password("no account has this password")


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.query(User).filter(User.email == normalize_email(email)).first()


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = get_user_by_email(db, email)
    # Always check a hash, so response time does not reveal which emails have accounts.
    matches = verify_password(password, user.hashed_password if user else _UNUSED_HASH)
    return user if user and matches else None


def create_user(
    db: Session, email: str, password: str, marketing_opt_in: bool = False, approved: bool = True
) -> User:
    user = User(
        email=normalize_email(email),
        hashed_password=hash_password(password),
        marketing_opt_in=marketing_opt_in,
        approved=approved,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user_id = request.session.get("user_id")
    if user_id is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")
    return user
