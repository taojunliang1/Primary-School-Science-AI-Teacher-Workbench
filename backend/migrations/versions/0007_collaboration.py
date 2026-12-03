"""Invitation accounts and immutable shared teacher files."""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def record():
    return [sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("created_at", sa.DateTime(), nullable=False)]


def upgrade():
    op.add_column("users", sa.Column("role", sa.String(16), nullable=False, server_default="teacher"))
    op.create_table("teacher_workspaces", *record(),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False))
    op.create_index("ix_teacher_workspaces_owner_id", "teacher_workspaces", ["owner_id"])
    op.create_table("workspace_members", *record(),
        sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("teacher_workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.UniqueConstraint("workspace_id", "user_id", name="uq_workspace_member"),
        sa.CheckConstraint("role IN ('editor','viewer')", name=op.f("ck_workspace_members_member_role")))
    op.create_index("ix_workspace_members_workspace_id", "workspace_members", ["workspace_id"])
    op.create_index("ix_workspace_members_user_id", "workspace_members", ["user_id"])
    op.create_table("shared_invitations", *record(),
        sa.Column("code_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("creator_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("teacher_workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id", ondelete="CASCADE"), nullable=True),
        sa.Column("account_role", sa.String(16), nullable=False),
        sa.Column("member_role", sa.String(16)), sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("used_at", sa.DateTime()),
        sa.Column("used_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("revoked", sa.Boolean(), nullable=False))
    op.create_index("ix_shared_invitations_workspace_id", "shared_invitations", ["workspace_id"])
    op.create_table("shared_files", *record(),
        sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("teacher_workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(120), nullable=False), sa.Column("revision", sa.Integer(), nullable=False))
    op.create_index("ix_shared_files_workspace_id", "shared_files", ["workspace_id"])
    op.create_table("shared_file_versions", *record(),
        sa.Column("file_id", sa.Integer(), sa.ForeignKey("shared_files.id", ondelete="CASCADE"), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("filename", sa.String(180), nullable=False), sa.Column("mime_type", sa.String(120), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False), sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("storage_key", sa.String(32), nullable=False, unique=True),
        sa.Column("note", sa.String(1000), nullable=False), sa.Column("restored_from_revision", sa.Integer()),
        sa.Column("source_artifact_id", sa.String(32)),
        sa.UniqueConstraint("file_id", "revision", name="uq_shared_file_revision"))
    op.create_index("ix_shared_file_versions_file_id", "shared_file_versions", ["file_id"])
    op.create_table("shared_file_comments", *record(),
        sa.Column("file_id", sa.Integer(), sa.ForeignKey("shared_files.id", ondelete="CASCADE"), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("content", sa.Text(), nullable=False))
    op.create_index("ix_shared_file_comments_file_id", "shared_file_comments", ["file_id"])


def downgrade():
    # Never turn a parent/student login into a legacy teacher during rollback.
    if op.get_bind().execute(sa.text("SELECT id FROM users WHERE role <> 'teacher' LIMIT 1")).first():
        raise RuntimeError("存在家长或学生账号，请先备份并隔离这些账号后再降级，避免权限升级。")
    for table in ("shared_file_comments", "shared_file_versions", "shared_files", "shared_invitations", "workspace_members", "teacher_workspaces"):
        op.drop_table(table)
    op.drop_column("users", "role")
