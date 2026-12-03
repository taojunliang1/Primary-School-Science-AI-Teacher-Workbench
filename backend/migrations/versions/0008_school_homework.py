"""Private family homework and teacher-published evidence feedback."""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def record():
    return [sa.Column("id", sa.Integer(), primary_key=True), sa.Column("created_at", sa.DateTime(), nullable=False)]


def fk(name, table, cascade=False):
    return sa.Column(name, sa.Integer(), sa.ForeignKey(table + ".id", ondelete="CASCADE" if cascade else None), nullable=False)


def upgrade():
    with op.batch_alter_table("classes") as batch:
        batch.add_column(sa.Column("workspace_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_classes_workspace_id_teacher_workspaces", "teacher_workspaces", ["workspace_id"], ["id"], ondelete="CASCADE")
        batch.create_index("ix_classes_workspace_id", ["workspace_id"])
    op.create_table("family_student_links", *record(), fk("user_id","users",True), fk("student_id","students",True),
        sa.Column("relationship",sa.String(16),nullable=False), sa.UniqueConstraint("user_id","student_id",name="uq_family_student_links_pair"))
    op.create_index("ix_family_student_links_user_id","family_student_links",["user_id"])
    op.create_index("ix_family_student_links_student_id","family_student_links",["student_id"])
    op.create_table("homework_assignments", *record(), fk("class_id","classes",True), fk("author_id","users"),
        sa.Column("revision",sa.Integer(),nullable=False),sa.Column("status",sa.String(16),nullable=False),
        sa.Column("title",sa.String(120),nullable=False),sa.Column("instructions",sa.Text(),nullable=False),
        sa.Column("subject_id",sa.String(48),nullable=False),sa.Column("due_at",sa.DateTime()),
        sa.Column("knowledge_points",sa.JSON(),nullable=False),sa.Column("questions",sa.JSON(),nullable=False))
    op.create_index("ix_homework_assignments_class_id","homework_assignments",["class_id"])
    op.create_table("homework_submissions", *record(), fk("assignment_id","homework_assignments",True), fk("student_id","students",True),fk("author_id","users"),
        sa.Column("attempt",sa.Integer(),nullable=False),sa.Column("text",sa.Text(),nullable=False),sa.Column("ai_consent",sa.Boolean(),nullable=False),
        sa.Column("images",sa.JSON(),nullable=False),sa.Column("storage_id",sa.String(32),nullable=False,unique=True),
        sa.UniqueConstraint("assignment_id","student_id","attempt",name="uq_homework_submissions_attempt"))
    op.create_index("ix_homework_submissions_assignment_id","homework_submissions",["assignment_id"])
    op.create_index("ix_homework_submissions_student_id","homework_submissions",["student_id"])
    op.create_table("homework_reviews", *record(), fk("submission_id","homework_submissions",True),
        sa.Column("revision",sa.Integer(),nullable=False),sa.Column("content",sa.JSON(),nullable=False),sa.Column("published_revision",sa.Integer()),
        sa.UniqueConstraint("submission_id",name="uq_homework_reviews_submission_id"))
    op.create_table("homework_feedback", *record(), fk("submission_id","homework_submissions",True), fk("author_id","users"),
        sa.Column("revision",sa.Integer(),nullable=False),sa.Column("content",sa.JSON(),nullable=False),
        sa.UniqueConstraint("submission_id","revision",name="uq_homework_feedback_revision"))
    op.create_index("ix_homework_feedback_submission_id","homework_feedback",["submission_id"])
    op.create_table("homework_acknowledgements", *record(), fk("feedback_id","homework_feedback",True),fk("user_id","users"),
        sa.UniqueConstraint("feedback_id","user_id",name="uq_homework_acknowledgements_pair"))
    op.create_index("ix_homework_acknowledgements_feedback_id","homework_acknowledgements",["feedback_id"])
    op.create_table("homework_comments", *record(), fk("submission_id","homework_submissions",True),fk("author_id","users"),sa.Column("content",sa.String(1200),nullable=False))
    op.create_index("ix_homework_comments_submission_id","homework_comments",["submission_id"])
    op.create_table("class_analysis_suggestions",sa.Column("class_id",sa.Integer(),sa.ForeignKey("classes.id",ondelete="CASCADE"),primary_key=True),
        sa.Column("basis",sa.String(64),nullable=False),sa.Column("content",sa.JSON(),nullable=False))


def downgrade():
    connection = op.get_bind()
    # MySQL DDL commits independently: guard BEFORE any table drop, including
    # accounts that would cause 0007 to refuse the following downgrade.
    if connection.execute(sa.text("SELECT id FROM users WHERE role <> 'teacher' LIMIT 1")).first():
        raise RuntimeError("存在家长/学生账号，拒绝删除家校数据；请在另一数据库恢复旧备份，数据尚未删除。")
    if connection.execute(sa.text("SELECT id FROM classes WHERE workspace_id IS NOT NULL LIMIT 1")).first():
        raise RuntimeError("存在工作空间班级，拒绝丢失班级权限关系；请在另一数据库恢复旧备份，数据尚未删除。")
    for table in ("homework_assignments","family_student_links"):
        if connection.execute(sa.text(f"SELECT id FROM {table} LIMIT 1")).first():
            raise RuntimeError("存在家校协同业务记录，拒绝直接降级删除；请在另一数据库恢复旧备份，数据尚未删除。")
    for table in ("class_analysis_suggestions","homework_comments","homework_acknowledgements","homework_feedback",
                  "homework_reviews","homework_submissions","homework_assignments","family_student_links"):
        op.drop_table(table)
    with op.batch_alter_table("classes") as batch:
        batch.drop_index("ix_classes_workspace_id")
        batch.drop_constraint("fk_classes_workspace_id_teacher_workspaces",type_="foreignkey")
        batch.drop_column("workspace_id")
