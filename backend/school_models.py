from datetime import datetime, timezone

from sqlalchemy import Boolean, ForeignKey, Integer, JSON, String, Text, DateTime, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .models import Base, Record


class UTCRecord(Record):
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))


class FamilyStudentLink(UTCRecord, Base):
    __tablename__ = "family_student_links"
    __table_args__ = (UniqueConstraint("user_id", "student_id", name="uq_family_student_links_pair"),)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    relationship: Mapped[str] = mapped_column(String(16))


class HomeworkAssignment(UTCRecord, Base):
    __tablename__ = "homework_assignments"
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    revision: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(16), default="draft")
    title: Mapped[str] = mapped_column(String(120))
    instructions: Mapped[str] = mapped_column(Text)
    subject_id: Mapped[str] = mapped_column(String(48), default="primary-science")
    due_at: Mapped[datetime | None] = mapped_column(DateTime)
    knowledge_points: Mapped[list] = mapped_column(JSON)
    questions: Mapped[list] = mapped_column(JSON)


class HomeworkSubmission(UTCRecord, Base):
    __tablename__ = "homework_submissions"
    __table_args__ = (UniqueConstraint("assignment_id", "student_id", "attempt", name="uq_homework_submissions_attempt"),)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("homework_assignments.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    attempt: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    ai_consent: Mapped[bool] = mapped_column(Boolean, default=False)
    images: Mapped[list] = mapped_column(JSON)
    storage_id: Mapped[str] = mapped_column(String(32), unique=True)


class HomeworkReview(UTCRecord, Base):
    __tablename__ = "homework_reviews"
    submission_id: Mapped[int] = mapped_column(ForeignKey("homework_submissions.id", ondelete="CASCADE"), unique=True)
    revision: Mapped[int] = mapped_column(Integer)
    content: Mapped[dict] = mapped_column(JSON)
    published_revision: Mapped[int | None] = mapped_column(Integer)


class HomeworkFeedback(UTCRecord, Base):
    __tablename__ = "homework_feedback"
    __table_args__ = (UniqueConstraint("submission_id", "revision", name="uq_homework_feedback_revision"),)
    submission_id: Mapped[int] = mapped_column(ForeignKey("homework_submissions.id", ondelete="CASCADE"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    content: Mapped[dict] = mapped_column(JSON)


class HomeworkAcknowledgement(UTCRecord, Base):
    __tablename__ = "homework_acknowledgements"
    __table_args__ = (UniqueConstraint("feedback_id", "user_id", name="uq_homework_acknowledgements_pair"),)
    feedback_id: Mapped[int] = mapped_column(ForeignKey("homework_feedback.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))


class HomeworkComment(UTCRecord, Base):
    __tablename__ = "homework_comments"
    submission_id: Mapped[int] = mapped_column(ForeignKey("homework_submissions.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    content: Mapped[str] = mapped_column(String(1200))


class ClassAnalysisSuggestion(Base):
    __tablename__ = "class_analysis_suggestions"
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), primary_key=True)
    basis: Mapped[str] = mapped_column(String(64))
    content: Mapped[dict] = mapped_column(JSON)
