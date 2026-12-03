"""Versioned teacher sharing and single-use membership invitations."""
from datetime import datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .models import Base, Record


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class UTCRecord(Record):
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class TeacherWorkspace(UTCRecord, Base):
    __tablename__ = "teacher_workspaces"
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(80))


class WorkspaceMember(UTCRecord, Base):
    __tablename__ = "workspace_members"
    __table_args__ = (UniqueConstraint("workspace_id", "user_id", name="uq_workspace_member"),
                     CheckConstraint("role IN ('editor','viewer')", name="member_role"))
    workspace_id: Mapped[int] = mapped_column(ForeignKey("teacher_workspaces.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(16))


class SharedInvitation(UTCRecord, Base):
    __tablename__ = "shared_invitations"
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    creator_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    workspace_id: Mapped[int] = mapped_column(ForeignKey("teacher_workspaces.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    account_role: Mapped[str] = mapped_column(String(16))
    member_role: Mapped[str | None] = mapped_column(String(16))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[datetime | None] = mapped_column(DateTime)
    used_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class SharedFile(UTCRecord, Base):
    __tablename__ = "shared_files"
    workspace_id: Mapped[int] = mapped_column(ForeignKey("teacher_workspaces.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    revision: Mapped[int] = mapped_column(Integer, default=1)


class SharedFileVersion(UTCRecord, Base):
    __tablename__ = "shared_file_versions"
    __table_args__ = (UniqueConstraint("file_id", "revision", name="uq_shared_file_revision"),)
    file_id: Mapped[int] = mapped_column(ForeignKey("shared_files.id", ondelete="CASCADE"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    filename: Mapped[str] = mapped_column(String(180))
    mime_type: Mapped[str] = mapped_column(String(120))
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(32), unique=True)
    note: Mapped[str] = mapped_column(String(1000), default="")
    restored_from_revision: Mapped[int | None] = mapped_column(Integer)
    source_artifact_id: Mapped[str | None] = mapped_column(String(32))


class SharedFileComment(UTCRecord, Base):
    __tablename__ = "shared_file_comments"
    file_id: Mapped[int] = mapped_column(ForeignKey("shared_files.id", ondelete="CASCADE"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    content: Mapped[str] = mapped_column(Text)
