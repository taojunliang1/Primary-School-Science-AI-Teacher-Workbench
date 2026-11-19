"""Keep immutable snapshots of the editable source and its published PPTX."""

from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "courseware_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("courseware_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("summary", sa.String(240), nullable=False),
        sa.Column("slides_json", sa.JSON(), nullable=False),
        sa.Column("artifact_id", sa.String(32), nullable=False),
        sa.Column("slide_count", sa.Integer(), nullable=False),
        sa.UniqueConstraint("project_id", "revision", name="uq_courseware_versions_revision"),
    )
    # Earlier revisions had no trustworthy project-to-artifact association.
    # Only the known current source is backfilled; created_at is its archive time.
    op.execute(
        "INSERT INTO courseware_versions "
        "(project_id, revision, summary, slides_json, artifact_id, slide_count) "
        "SELECT id, revision, '升级时归档的当前课件', slides_json, artifact_id, slide_count "
        "FROM courseware_projects"
    )


def downgrade():
    op.drop_table("courseware_versions")
