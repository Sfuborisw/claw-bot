"""SQLite persistence (SQLAlchemy 2.0): conversation memory + user profile.

Two tables:
  - messages:  every user/assistant turn, used to rebuild context.
  - profile:   simple key/value store for user preferences and facts
               the bot learns over time (language, how to address you, etc).
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import String, Text, create_engine, select
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
)

from .config import settings


class Base(DeclarativeBase):
    pass


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    role: Mapped[str] = mapped_column(String(16))  # "user" or "assistant"
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(
        default=lambda: dt.datetime.now(dt.timezone.utc)
    )


class Profile(Base):
    __tablename__ = "profile"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)


engine = create_engine(f"sqlite:///{settings.db_path}", echo=False)


def init_db() -> None:
    """Create tables if they don't exist. Safe to call on every startup."""
    Base.metadata.create_all(engine)


def save_message(role: str, content: str) -> None:
    with Session(engine) as session:
        session.add(Message(role=role, content=content))
        session.commit()


def recent_messages(limit: int) -> list[dict[str, str]]:
    """Return the last `limit` messages in chronological order,
    shaped for the Claude API: [{"role": ..., "content": ...}, ...]."""
    with Session(engine) as session:
        rows = session.scalars(
            select(Message).order_by(Message.id.desc()).limit(limit)
        ).all()
    rows.reverse()  # back to chronological
    return [{"role": m.role, "content": m.content} for m in rows]


def get_profile() -> dict[str, str]:
    with Session(engine) as session:
        rows = session.scalars(select(Profile)).all()
    return {p.key: p.value for p in rows}


def set_profile(key: str, value: str) -> None:
    with Session(engine) as session:
        existing = session.get(Profile, key)
        if existing:
            existing.value = value
        else:
            session.add(Profile(key=key, value=value))
        session.commit()


def clear_messages() -> int:
    """Delete all stored messages. Returns how many were removed."""
    with Session(engine) as session:
        rows = session.scalars(select(Message)).all()
        count = len(rows)
        for m in rows:
            session.delete(m)
        session.commit()
    return count
