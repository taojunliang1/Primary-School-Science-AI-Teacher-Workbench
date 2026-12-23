"""Class-level period reports and scoped teacher-only advice."""

from alembic import op
import sqlalchemy as sa

revision = "0009_mistake_reports"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "mistake_archives",
        sa.Column("class_id", sa.Integer(), sa.ForeignKey("classes.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("period", sa.String(8), primary_key=True),
        sa.Column("start_date", sa.Date(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("content", sa.JSON(), nullable=False),
    )
    op.create_table(
        "mistake_advice",
        sa.Column("basis", sa.String(64), primary_key=True),
        sa.Column("class_id", sa.Integer(), sa.ForeignKey("classes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("content", sa.JSON(), nullable=False),
    )
    op.create_index("ix_mistake_advice_class_id", "mistake_advice", ["class_id"])


def downgrade():
    for table in ("mistake_archives", "mistake_advice"):
        if op.get_bind().execute(sa.text(f"SELECT class_id FROM {table} LIMIT 1")).first():
            raise RuntimeError("存在错题汇总或讲评建议，请在另一数据库恢复旧备份以保留记录。")
    op.drop_table("mistake_advice")
    op.drop_table("mistake_archives")
