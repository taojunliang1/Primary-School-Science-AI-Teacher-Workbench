"""Subject packages and teacher-confirmed experiment evidence diagnoses."""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("lesson_units") as batch:
        batch.add_column(sa.Column("subject_id", sa.String(48), nullable=False, server_default="primary-science"))
        batch.drop_constraint("uq_lesson_units_identity", type_="unique")
        batch.create_unique_constraint("uq_lesson_units_identity", ["user_id", "subject_id", "grade", "semester", "title"])
    op.create_table("lesson_diagnoses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lesson_id", sa.Integer(), sa.ForeignKey("lesson_units.id", ondelete="CASCADE"), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("student_alias", sa.String(40), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("rubric_revision", sa.Integer(), nullable=False),
        sa.Column("basis", sa.String(64), nullable=False),
        sa.Column("criteria", sa.JSON(), nullable=False),
        sa.Column("images", sa.JSON(), nullable=False),
        sa.Column("storage_id", sa.String(32), nullable=False),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(), nullable=True),
        sa.Column("appended_revision", sa.Integer(), nullable=True),
        sa.CheckConstraint("status IN ('draft', 'confirmed')", name=op.f("ck_lesson_diagnoses_status")),
        sa.UniqueConstraint("storage_id", name="uq_lesson_diagnoses_storage_id"))
    op.create_index("ix_lesson_diagnoses_user_id", "lesson_diagnoses", ["user_id"])
    op.create_index("ix_lesson_diagnoses_lesson_created", "lesson_diagnoses", ["lesson_id", "created_at"])


def downgrade():
    # A downgrade must not silently discard cross-subject lessons with equal names.
    connection = op.get_bind()
    duplicates = connection.execute(sa.text(
        "SELECT user_id FROM lesson_units GROUP BY user_id,grade,semester,title HAVING COUNT(*) > 1"
    )).first()
    if duplicates:
        raise RuntimeError("存在跨学科同名备课包，请先重命名后再降级；数据尚未删除。")
    op.drop_table("lesson_diagnoses")
    with op.batch_alter_table("lesson_units") as batch:
        batch.drop_constraint("uq_lesson_units_identity", type_="unique")
        batch.drop_column("subject_id")
        batch.create_unique_constraint("uq_lesson_units_identity", ["user_id", "grade", "semester", "title"])
