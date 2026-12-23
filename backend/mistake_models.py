"""Only summaries are persisted. Individual mistakes come from published feedback."""

from datetime import date, datetime, timezone

from sqlalchemy import Date, DateTime, ForeignKey, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from .models import Base


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class MistakeArchive(Base):
    __tablename__ = "mistake_archives"
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), primary_key=True)
    period: Mapped[str] = mapped_column(String(8), primary_key=True)
    start_date: Mapped[date] = mapped_column(Date, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    content: Mapped[dict] = mapped_column(JSON)


class MistakeAdvice(Base):
    __tablename__ = "mistake_advice"
    basis: Mapped[str] = mapped_column(String(64), primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)
    content: Mapped[dict] = mapped_column(JSON)
