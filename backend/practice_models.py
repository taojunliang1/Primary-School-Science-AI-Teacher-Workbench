"""Teacher-approved questions are immutable so older practice remains reviewable."""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .models import Base, UTCRecord


class PracticeQuestion(UTCRecord, Base):
    __tablename__ = "practice_questions"
    __table_args__ = (
        UniqueConstraint("class_id", "active_key", name="uq_practice_questions_active"),
    )
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"))
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    knowledge_point_id: Mapped[str] = mapped_column(String(48))
    question_type: Mapped[str] = mapped_column(String(16))
    prompt: Mapped[str] = mapped_column(Text)
    options: Mapped[list] = mapped_column(JSON)
    answer_index: Mapped[int]
    explanation: Mapped[str] = mapped_column(Text)
    # NULL retires the question without blocking a corrected edition.
    active_key: Mapped[str | None] = mapped_column(String(64))


class PracticeSession(UTCRecord, Base):
    __tablename__ = "practice_sessions"
    __table_args__ = (
        Index("ix_practice_sessions_student_status", "student_id", "submitted_at"),
    )
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    knowledge_point_id: Mapped[str] = mapped_column(String(48))
    question_type: Mapped[str | None] = mapped_column(String(16))
    label: Mapped[str] = mapped_column(String(80))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime)


class PracticeItem(Base):
    __tablename__ = "practice_items"
    session_id: Mapped[int] = mapped_column(ForeignKey("practice_sessions.id", ondelete="CASCADE"), primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("practice_questions.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int]
    selected_index: Mapped[int | None]
