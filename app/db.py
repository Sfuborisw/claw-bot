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


class Reminder(Base):
    __tablename__ = "reminders"

    id: Mapped[int] = mapped_column(primary_key=True)
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(
        default=lambda: dt.datetime.now(dt.timezone.utc)
    )


class SeenNews(Base):
    __tablename__ = "seen_news"

    key: Mapped[str] = mapped_column(String(256), primary_key=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        default=lambda: dt.datetime.now(dt.timezone.utc)
    )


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


def add_reminder(content: str) -> int:
    """Insert a reminder and return its id."""
    with Session(engine) as session:
        row = Reminder(content=content)
        session.add(row)
        session.commit()
        return row.id


def list_reminders() -> list[dict]:
    """All reminders, oldest first."""
    with Session(engine) as session:
        rows = session.scalars(
            select(Reminder).order_by(Reminder.id)
        ).all()
    return [
        {"id": r.id, "content": r.content, "created_at": r.created_at}
        for r in rows
    ]


def delete_reminder(reminder_id: int) -> bool:
    """Delete by id. Returns False if it didn't exist."""
    with Session(engine) as session:
        row = session.get(Reminder, reminder_id)
        if row is None:
            return False
        session.delete(row)
        session.commit()
        return True


def filter_unseen_news(keys: list[str]) -> list[str]:
    """Return the subset of keys not yet in seen_news."""
    if not keys:
        return []
    with Session(engine) as session:
        existing = set(
            session.scalars(
                select(SeenNews.key).where(SeenNews.key.in_(keys))
            ).all()
        )
    return [k for k in keys if k not in existing]


def mark_news_seen(keys: list[str]) -> None:
    if not keys:
        return
    with Session(engine) as session:
        for k in keys:
            if session.get(SeenNews, k) is None:
                session.add(SeenNews(key=k))
        session.commit()


def prune_seen_news(keep: int = 1000) -> None:
    """Keep only the most recent `keep` seen-news rows."""
    with Session(engine) as session:
        rows = session.scalars(
            select(SeenNews).order_by(SeenNews.created_at.desc())
        ).all()
        for row in rows[keep:]:
            session.delete(row)
        session.commit()
