"""Add private, teacher-confirmed lesson rubrics."""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("lesson_rubrics",
        sa.Column("lesson_id", sa.Integer(), sa.ForeignKey("lesson_units.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("basis", sa.String(64), nullable=False),
        sa.Column("criteria", sa.JSON(), nullable=False))


def downgrade():
    op.drop_table("lesson_rubrics")
