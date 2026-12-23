"""Teacher-approved variants and private practice history."""
from alembic import op
import sqlalchemy as sa


revision = "0010"
down_revision = "0009_mistake_reports"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "practice_questions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("class_id", sa.Integer(), sa.ForeignKey("classes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("knowledge_point_id", sa.String(48), nullable=False),
        sa.Column("question_type", sa.String(16), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("options", sa.JSON(), nullable=False),
        sa.Column("answer_index", sa.Integer(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("active_key", sa.String(64)),
        sa.UniqueConstraint("class_id", "active_key", name="uq_practice_questions_active"),
    )
    op.create_table(
        "practice_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("class_id", sa.Integer(), sa.ForeignKey("classes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("knowledge_point_id", sa.String(48), nullable=False),
        sa.Column("question_type", sa.String(16)),
        sa.Column("label", sa.String(80), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("submitted_at", sa.DateTime()),
    )
    op.create_index("ix_practice_sessions_class_id", "practice_sessions", ["class_id"])
    op.create_index("ix_practice_sessions_student_status", "practice_sessions", ["student_id", "submitted_at"])
    op.create_table(
        "practice_items",
        sa.Column("session_id", sa.Integer(), sa.ForeignKey("practice_sessions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("question_id", sa.Integer(), sa.ForeignKey("practice_questions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("selected_index", sa.Integer()),
    )


def downgrade():
    connection = op.get_bind()
    if connection.execute(sa.text("SELECT id FROM practice_questions LIMIT 1")).first():
        raise RuntimeError("已有练习题或作答记录，请在另一数据库恢复旧备份，以免丢失题库与学习记录。")
    op.drop_table("practice_items")
    op.drop_table("practice_sessions")
    op.drop_table("practice_questions")
