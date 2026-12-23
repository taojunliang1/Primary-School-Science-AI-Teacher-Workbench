from datetime import date as CalendarDate, datetime, timezone

from sqlalchemy import JSON, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, MetaData, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.mysql import VARCHAR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_name)s",
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    })


class Record:
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class UTCRecord(Record):
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))


class TeacherOwned:
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


class User(Record, Base):
    __tablename__ = "users"
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(80))
    avatar: Mapped[str | None] = mapped_column(String(512))
    role: Mapped[str] = mapped_column(String(16), default="teacher", server_default="teacher")


class Todo(Record, TeacherOwned, Base):
    __tablename__ = "todos"
    __table_args__ = (
        Index("ix_todos_user_date", "user_id", "date"),
        UniqueConstraint("user_id", "legacy_key", name="uq_todos_user_legacy_key"),
        CheckConstraint("priority IN ('normal', 'high', 'low')", name="priority"),
    )
    content: Mapped[str] = mapped_column(String(80))
    priority: Mapped[str] = mapped_column(String(8), default="normal")
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    date: Mapped[CalendarDate] = mapped_column(Date)
    legacy_key: Mapped[str | None] = mapped_column(String(128))


class Course(Record, TeacherOwned, Base):
    __tablename__ = "courses"
    day_of_week: Mapped[int] = mapped_column(Integer)
    period: Mapped[str] = mapped_column(String(32))
    class_name: Mapped[str] = mapped_column(String(80))
    course_name: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(20), default="scheduled")
    course_type: Mapped[str | None] = mapped_column(String(12))
    important: Mapped[bool | None] = mapped_column(Boolean)


class LessonUnit(Record, TeacherOwned, Base):
    __tablename__ = "lesson_units"
    __table_args__ = (
        UniqueConstraint("user_id", "subject_id", "grade", "semester", "title", name="uq_lesson_units_identity"),
    )
    subject_id: Mapped[str] = mapped_column(String(48), default="primary-science", server_default="primary-science")
    grade: Mapped[str] = mapped_column(String(24))
    semester: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(80))
    duration: Mapped[int] = mapped_column(Integer)
    objectives: Mapped[str] = mapped_column(Text)
    materials: Mapped[str] = mapped_column(Text)


class PrepSlotLink(Record, TeacherOwned, Base):
    __tablename__ = "prep_slot_links"
    __table_args__ = (UniqueConstraint("user_id", "slot_key", name="uq_prep_slot_links_slot"),)

    slot_key: Mapped[str] = mapped_column(String(260).with_variant(VARCHAR(260, charset="ascii", collation="ascii_bin"), "mysql"))
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lesson_units.id", ondelete="CASCADE"), index=True)


class CoursewareProject(Record, Base):
    __tablename__ = "courseware_projects"
    __table_args__ = (UniqueConstraint("lesson_id", name="uq_courseware_projects_lesson"),)

    lesson_id: Mapped[int] = mapped_column(ForeignKey("lesson_units.id", ondelete="CASCADE"))
    slides_json: Mapped[dict] = mapped_column(JSON)
    artifact_id: Mapped[str] = mapped_column(String(32))
    slide_count: Mapped[int] = mapped_column(Integer)
    revision: Mapped[int] = mapped_column(Integer)


class CoursewareVersion(Record, Base):
    __tablename__ = "courseware_versions"
    __table_args__ = (UniqueConstraint("project_id", "revision", name="uq_courseware_versions_revision"),)

    project_id: Mapped[int] = mapped_column(ForeignKey("courseware_projects.id", ondelete="CASCADE"))
    revision: Mapped[int] = mapped_column(Integer)
    summary: Mapped[str] = mapped_column(String(240))
    slides_json: Mapped[dict] = mapped_column(JSON)
    artifact_id: Mapped[str] = mapped_column(String(32))
    slide_count: Mapped[int] = mapped_column(Integer)


class AIGeneration(Record, TeacherOwned, Base):
    __tablename__ = "ai_generations"
    type: Mapped[str] = mapped_column(String(32))
    prompt: Mapped[str] = mapped_column(Text)
    result_url: Mapped[str | None] = mapped_column(String(512))
    status: Mapped[str] = mapped_column(String(20), default="pending")


class SchoolClass(Record, TeacherOwned, Base):
    __tablename__ = "classes"
    class_name: Mapped[str] = mapped_column(String(80))
    grade: Mapped[str] = mapped_column(String(24))
    student_count: Mapped[int] = mapped_column(Integer, default=0)
    workspace_id: Mapped[int | None] = mapped_column(ForeignKey("teacher_workspaces.id", ondelete="CASCADE"), index=True)


class Student(Record, Base):
    __tablename__ = "students"
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    group_name: Mapped[str | None] = mapped_column(String(80))


class ExperimentReport(Record, Base):
    __tablename__ = "experiment_reports"
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True)
    experiment_name: Mapped[str] = mapped_column(String(120))
    report_url: Mapped[str] = mapped_column(String(512))
    ai_feedback: Mapped[str | None] = mapped_column(Text)
    score: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="pending")


class StudentWork(Record, Base):
    __tablename__ = "student_works"
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    image_url: Mapped[str | None] = mapped_column(String(512))
    award_level: Mapped[str | None] = mapped_column(String(40))


class LessonRubric(Base):
    __tablename__ = "lesson_rubrics"
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lesson_units.id", ondelete="CASCADE"), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer)
    basis: Mapped[str] = mapped_column(String(64))
    criteria: Mapped[list] = mapped_column(JSON)


class LessonDiagnosis(Record, TeacherOwned, Base):
    __tablename__ = "lesson_diagnoses"
    __table_args__ = (
        Index("ix_lesson_diagnoses_lesson_created", "lesson_id", "created_at"),
        CheckConstraint("status IN ('draft', 'confirmed')", name="status"),
    )
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lesson_units.id", ondelete="CASCADE"))
    revision: Mapped[int] = mapped_column(Integer, default=1)
    student_alias: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(16), default="draft")
    rubric_revision: Mapped[int] = mapped_column(Integer)
    basis: Mapped[str] = mapped_column(String(64))
    criteria: Mapped[list] = mapped_column(JSON)
    images: Mapped[list] = mapped_column(JSON)
    storage_id: Mapped[str] = mapped_column(String(32), unique=True)
    content: Mapped[dict] = mapped_column(JSON)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime)
    appended_revision: Mapped[int | None] = mapped_column(Integer)


# Register the additional tables on the same SQLAlchemy metadata for migrations.
from . import collaboration_models as _collaboration_models
from . import school_models as _school_models
from . import mistake_models as _mistake_models
from . import practice_models as _practice_models
