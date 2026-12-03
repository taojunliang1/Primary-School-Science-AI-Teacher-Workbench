"""Hashed, expiring, single-use invitations shared by teacher and family flows."""
from datetime import timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe

from fastapi import HTTPException
from sqlalchemy import select, update

from .collaboration_models import SharedInvitation, TeacherWorkspace, WorkspaceMember, utcnow
from .models import SchoolClass, Student, User


def iso(value):
    return value.replace(tzinfo=timezone.utc).isoformat() if value else None


def invitation_view(invitation):
    return {"id": invitation.id, "workspaceId": invitation.workspace_id,
            "studentId": invitation.student_id, "accountRole": invitation.account_role,
            "memberRole": invitation.member_role, "expiresAt": iso(invitation.expires_at),
            "usedAt": iso(invitation.used_at), "revoked": invitation.revoked}


def create_invitation(db, user, workspace_id, *, account_role, student_id=None,
                      member_role=None, expires_in_hours=72):
    from .collaboration import require_workspace
    if account_role not in {"teacher", "parent", "student"} or not 1 <= expires_in_hours <= 168:
        raise HTTPException(422, "邀请角色或有效期不正确")
    require_workspace(db, user, workspace_id, write=True, manage=account_role == "teacher")
    if account_role == "teacher":
        if student_id is not None or member_role not in {"editor", "viewer"}:
            raise HTTPException(422, "教师邀请需要指定编辑者或查看者权限")
    else:
        if member_role is not None or not student_id or not db.scalar(select(Student.id).join(
                SchoolClass, Student.class_id == SchoolClass.id).where(
                    Student.id == student_id, SchoolClass.workspace_id == workspace_id)):
            raise HTTPException(404, "该空间中没有此学生")
    code = token_urlsafe(32)
    invitation = SharedInvitation(code_hash=sha256(code.encode()).hexdigest(), creator_id=user.id,
        workspace_id=workspace_id, student_id=student_id, account_role=account_role,
        member_role=member_role, expires_at=utcnow() + timedelta(hours=expires_in_hours), revoked=False)
    db.add(invitation)
    db.flush()
    return {**invitation_view(invitation), "code": code}


def available_invitation(db, code):
    from .collaboration import require_workspace
    if not isinstance(code, str) or not 32 <= len(code) <= 128:
        raise HTTPException(404, "邀请无效、已失效或已使用")
    invitation = db.scalar(select(SharedInvitation).where(
        SharedInvitation.code_hash == sha256(code.encode()).hexdigest(),
        SharedInvitation.used_at.is_(None), SharedInvitation.revoked.is_(False),
        SharedInvitation.expires_at > utcnow()).execution_options(populate_existing=True))
    if invitation is None:
        raise HTTPException(404, "邀请无效、已失效或已使用")
    creator = db.get(User, invitation.creator_id)
    if creator is None:
        raise HTTPException(404, "邀请无效、已失效或已使用")
    # Removing an editor also disables invitations issued through that authority.
    require_workspace(db, creator, invitation.workspace_id, write=True,
                      manage=invitation.account_role == "teacher")
    if invitation.account_role != "teacher" and not db.scalar(select(Student.id).join(
            SchoolClass, Student.class_id == SchoolClass.id).where(
                Student.id == invitation.student_id, SchoolClass.workspace_id == invitation.workspace_id)):
        raise HTTPException(404, "邀请关联已变更，请联系教师")
    return invitation


def redeem_invitation(db, invitation, user):
    # Serialize all redemptions for this account, including DIFFERENT codes.
    # A harmless write obtains the row lock on MySQL and the writer lock on
    # SQLite; FOR UPDATE alone is ignored by SQLite. Current reads below avoid
    # MySQL REPEATABLE READ reusing a snapshot from the invitation lookup.
    db.execute(update(User).where(User.id == user.id).values(role=User.role))
    current_role = db.scalar(select(User.role).where(User.id == user.id).with_for_update())
    if current_role != invitation.account_role:
        raise HTTPException(409, "当前账号身份与邀请不符，请切换账号或使用新账号注册")
    if invitation.account_role == "teacher":
        workspace = db.get(TeacherWorkspace, invitation.workspace_id)
        if workspace.owner_id == user.id or db.scalar(select(WorkspaceMember.id).where(
                WorkspaceMember.workspace_id == workspace.id, WorkspaceMember.user_id == user.id).with_for_update()):
            raise HTTPException(409, "该账号已经加入此空间")
    else:
        from .school_models import FamilyStudentLink
        links = db.scalars(select(FamilyStudentLink).where(FamilyStudentLink.user_id == user.id).with_for_update()).all()
        if any(link.student_id == invitation.student_id for link in links):
            raise HTTPException(409, "该账号已经关联此学生")
        if current_role == "student" and links:
            raise HTTPException(409, "学生账号只能关联本人，请使用独立账号")
    claimed = db.execute(update(SharedInvitation).where(
        SharedInvitation.id == invitation.id, SharedInvitation.used_at.is_(None),
        SharedInvitation.revoked.is_(False), SharedInvitation.expires_at > utcnow()).values(
            used_at=utcnow(), used_by=user.id))
    if claimed.rowcount != 1:
        raise HTTPException(409, "邀请已被使用或已失效")
    if current_role == "teacher":
        db.add(WorkspaceMember(workspace_id=invitation.workspace_id, user_id=user.id, role=invitation.member_role))
    else:
        db.add(FamilyStudentLink(user_id=user.id, student_id=invitation.student_id, relationship=current_role))
    db.flush()
