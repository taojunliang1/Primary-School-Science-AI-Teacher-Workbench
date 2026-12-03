"""Teacher workspaces, controlled invitations and immutable shared-file revisions."""
import base64
import binascii
from hashlib import sha256
from io import BytesIO
from pathlib import PurePosixPath
import re
from typing import Annotated, Literal
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from lxml import etree
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from pypdf.errors import PyPdfError
from pwdlib import PasswordHash
from sqlalchemy import delete, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .artifacts import ArtifactNotFound, artifact_path
from .collaboration_models import (SharedFile, SharedFileComment, SharedFileVersion, SharedInvitation,
                                   TeacherWorkspace, WorkspaceMember)
from .invitations import available_invitation, create_invitation, invitation_view, iso, redeem_invitation
from .models import User
from .schemas import Username

MAX_BYTES = 20 * 1024 * 1024
MAX_REVISION = 2147483647
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]
Revision = Annotated[int, Field(ge=1, le=MAX_REVISION)]
MemberRole = Literal["editor", "viewer"]
PASSWORDS = PasswordHash.recommended()


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class WorkspaceCreate(Request):
    name: Name


class RoleChange(Request):
    role: MemberRole


class MemberCreate(RoleChange):
    username: Username


class InviteCreate(Request):
    memberRole: MemberRole
    expiresInHours: int = Field(default=72, ge=1, le=168)


class InviteAccept(Request):
    code: str = Field(min_length=32, max_length=128)


class InviteRegister(InviteAccept):
    username: Username
    password: str = Field(min_length=8, max_length=128)
    name: Name


class Upload(Request):
    filename: str = Field(min_length=1, max_length=180)
    contentBase64: str = Field(min_length=1, max_length=((MAX_BYTES + 2) // 3) * 4)
    note: Note = ""


class FileCreate(Upload):
    title: str = Field(min_length=1, max_length=120)


class VersionCreate(Upload):
    baseRevision: Revision


class FileImport(Request):
    artifactId: str = Field(pattern=r"^[a-f0-9]{32}$")
    title: str | None = Field(default=None, min_length=1, max_length=120)
    note: Note = ""


class Restore(Request):
    baseRevision: Revision
    sourceRevision: Revision
    note: Note = ""


class CommentCreate(Request):
    revision: Revision
    content: str = Field(min_length=1, max_length=3000)


def workspace_role(db, user, workspace):
    if getattr(user, "role", "teacher") != "teacher":
        return None
    if workspace.owner_id == user.id:
        return "owner"
    return db.scalar(select(WorkspaceMember.role).where(
        WorkspaceMember.workspace_id == workspace.id, WorkspaceMember.user_id == user.id))


def require_workspace(db, user, workspace_id, write=False, manage=False):
    workspace = db.get(TeacherWorkspace, workspace_id)
    role = workspace_role(db, user, workspace) if workspace else None
    if role is None or (manage and role != "owner") or (write and role not in {"owner", "editor"}):
        raise HTTPException(404, "协作空间不存在或无此操作权限")
    return workspace


def workspace_view(db, user, workspace):
    return {"id": workspace.id, "name": workspace.name, "ownerId": workspace.owner_id,
            "role": workspace_role(db, user, workspace), "createdAt": iso(workspace.created_at)}


def member_view(user, role):
    return {"userId": user.id, "username": user.username, "name": user.name, "role": role}


def validate_file(filename, content):
    if not content or len(content) > MAX_BYTES:
        raise HTTPException(422, "文件不能为空且不能超过20MB")
    if filename != filename.strip() or any(c in filename for c in '/\\') or any(ord(c) < 32 for c in filename):
        raise HTTPException(422, "文件名不合法")
    extension = PurePosixPath(filename).suffix.lower()
    mime = {".ppt": "application/vnd.ms-powerpoint", ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            ".pdf": "application/pdf", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".txt": "text/plain"}
    if extension not in mime:
        raise HTTPException(422, "仅支持PPT、PPTX、PDF、DOCX、TXT文件")
    try:
        if extension in {".pptx", ".docx"}:
            with ZipFile(BytesIO(content)) as archive:
                entries = archive.infolist()
                if len(entries) > 2500 or sum(e.file_size for e in entries) > 100 * 1024 * 1024:
                    raise ValueError("archive limit")
                names = [e.filename for e in entries]
                if len(names) != len(set(names)) or any(e.flag_bits & 1 or e.file_size > 30 * 1024 * 1024
                        or e.file_size > max(1, e.compress_size) * 200 or '\\' in e.filename
                        or e.filename.startswith('/') or ':' in e.filename or '..' in PurePosixPath(e.filename).parts
                        or 'vbaproject' in e.filename.lower() for e in entries):
                    raise ValueError("unsafe archive")
                required = 'ppt/presentation.xml' if extension == '.pptx' else 'word/document.xml'
                expected = '{http://schemas.openxmlformats.org/presentationml/2006/main}presentation' if extension == '.pptx' else '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}document'
                for name in ("[Content_Types].xml", required):
                    raw = archive.read(name)
                    if b'<!DOCTYPE' in raw or b'<!ENTITY' in raw:
                        raise ValueError("xml declaration")
                    node = etree.fromstring(raw, etree.XMLParser(resolve_entities=False, no_network=True))
                    if name == required and node.tag != expected:
                        raise ValueError("file type")
        elif extension == '.ppt':
            if len(content) < 512 or not content.startswith(bytes.fromhex('D0CF11E0A1B11AE1')) or b'P\x00o\x00w\x00e\x00r\x00P\x00o\x00i\x00n\x00t\x00 \x00D\x00o\x00c\x00u\x00m\x00e\x00n\x00t\x00' not in content:
                raise ValueError("not a PowerPoint OLE file")
        elif extension == '.pdf':
            from pypdf import PdfReader
            if not content.startswith(b'%PDF-'):
                raise ValueError("pdf signature")
            reader = PdfReader(BytesIO(content), strict=True)
            if reader.is_encrypted or not reader.trailer.get('/Root'):
                raise ValueError("encrypted or invalid pdf")
        else:
            decoded = content.decode('utf-8-sig')
            if not decoded.strip() or any(ord(c) < 32 and c not in '\n\r\t' for c in decoded):
                raise ValueError("not UTF-8 text")
    except (ValueError, KeyError, BadZipFile, OSError, etree.XMLSyntaxError, RuntimeError, PyPdfError):
        raise HTTPException(422, "文件内容与格式不符、已加密或超出安全容量，请检查后重传") from None
    return mime[extension]


def decode_upload(payload):
    try:
        content = base64.b64decode(payload.contentBase64, validate=True)
    except (ValueError, binascii.Error):
        raise HTTPException(422, "上传文件编码无效") from None
    return content, validate_file(payload.filename, content)


def file_path(root, workspace_id, key):
    if not re.fullmatch(r'[a-f0-9]{32}', key):
        raise HTTPException(404, "文件不存在")
    return root / str(workspace_id) / key


def version_view(db, version):
    author = db.get(User, version.author_id)
    return {"id": version.id, "revision": version.revision, "filename": version.filename,
            "size": version.size, "sha256": version.sha256, "note": version.note,
            "authorId": version.author_id, "authorName": author.name if author else "已移除账号",
            "createdAt": iso(version.created_at), "restoredFromRevision": version.restored_from_revision}


def comment_view(db, comment):
    author = db.get(User, comment.author_id)
    return {"id": comment.id, "revision": comment.revision, "content": comment.content,
            "authorId": comment.author_id, "authorName": author.name if author else "已移除账号",
            "createdAt": iso(comment.created_at)}


def file_view(db, file, detail=False):
    versions = db.scalars(select(SharedFileVersion).where(SharedFileVersion.file_id == file.id)
                          .order_by(SharedFileVersion.revision.desc())).all()
    latest = versions[0]
    value = {"id": file.id, "workspaceId": file.workspace_id, "title": file.title,
             "revision": file.revision, "filename": latest.filename, "size": latest.size,
             "sha256": latest.sha256, "authorId": latest.author_id,
             "authorName": db.get(User, latest.author_id).name,
             "createdAt": iso(file.created_at), "updatedAt": iso(latest.created_at)}
    if detail:
        value.update(versions=[version_view(db, v) for v in versions], comments=[comment_view(db, c)
            for c in db.scalars(select(SharedFileComment).where(SharedFileComment.file_id == file.id)
                                .order_by(SharedFileComment.id)).all()])
    return value


def require_file(db, user, file_id, write=False):
    file = db.get(SharedFile, file_id)
    if not file:
        raise HTTPException(404, "共享文件不存在")
    require_workspace(db, user, file.workspace_id, write=write)
    return file


def append_version(db, root, file, user, content, filename, mime, note, *, restored=None, source=None):
    key = uuid4().hex
    target = file_path(root, file.workspace_id, key)
    target.parent.mkdir(parents=True, exist_ok=True)
    version = SharedFileVersion(file_id=file.id, revision=file.revision, author_id=user.id,
        filename=filename, mime_type=mime, size=len(content), sha256=sha256(content).hexdigest(),
        storage_key=key, note=note, restored_from_revision=restored, source_artifact_id=source)
    created = False
    try:
        with target.open('xb') as stream:
            created = True
            stream.write(content)
        db.add(version)
        db.commit()
    except Exception:
        db.rollback()
        if created:
            target.unlink(missing_ok=True)
        raise
    return file_view(db, file, detail=True)


def advance(db, file, base_revision):
    if base_revision == MAX_REVISION or db.execute(update(SharedFile).where(
            SharedFile.id == file.id, SharedFile.revision == base_revision).values(revision=base_revision + 1)).rowcount != 1:
        db.rollback()
        raise HTTPException(409, "文件已更新，请刷新版本后重试")
    db.refresh(file)


def build_collaboration_router(get_db, strict_teacher, strict_user, ppt_master, issue_token):
    def private_response(response: Response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'

    router = APIRouter(prefix="/collaboration", tags=["教师协作"], dependencies=[Depends(private_response)])
    root = ppt_master.artifact_dir / '.collaboration-files'

    def login_result(user):
        return {"access_token": issue_token(user), "token_type": "bearer", "user": {
            "id": user.id, "username": user.username, "name": user.name, "role": user.role}}

    @router.get('/workspaces')
    def workspaces(db: Session = Depends(get_db), user: User = Depends(strict_teacher)):
        memberships = select(WorkspaceMember.workspace_id).where(WorkspaceMember.user_id == user.id)
        rows = db.scalars(select(TeacherWorkspace).where(or_(TeacherWorkspace.owner_id == user.id,
            TeacherWorkspace.id.in_(memberships))).order_by(TeacherWorkspace.id)).all()
        return [workspace_view(db, user, row) for row in rows]

    @router.post('/workspaces', status_code=201)
    def create_workspace(payload: WorkspaceCreate, db: Session = Depends(get_db), user: User = Depends(strict_teacher)):
        workspace = TeacherWorkspace(owner_id=user.id, name=payload.name)
        db.add(workspace); db.commit()
        return workspace_view(db, user, workspace)

    @router.get('/workspaces/{workspace_id}/members')
    def members(workspace_id: int, db: Session = Depends(get_db), user: User = Depends(strict_teacher)):
        workspace = require_workspace(db, user, workspace_id)
        result = [member_view(db.get(User, workspace.owner_id), 'owner')]
        result.extend(member_view(member, role) for member, role in db.execute(select(User, WorkspaceMember.role)
            .join(WorkspaceMember, User.id == WorkspaceMember.user_id).where(WorkspaceMember.workspace_id == workspace_id)))
        return result

    @router.post('/workspaces/{workspace_id}/members', status_code=201)
    def add_member(workspace_id: int, payload: MemberCreate, db: Session = Depends(get_db), user: User = Depends(strict_teacher)):
        workspace = require_workspace(db, user, workspace_id, manage=True)
        target = db.scalar(select(User).where(User.username == payload.username, User.role == 'teacher'))
        if not target:
            raise HTTPException(404, "未找到已注册教师，请使用邀请链接")
        if target.id == workspace.owner_id:
            raise HTTPException(409, "空间创建者已拥有管理权限")
        db.add(WorkspaceMember(workspace_id=workspace_id, user_id=target.id, role=payload.role))
        try: db.commit()
        except IntegrityError:
            db.rollback(); raise HTTPException(409, "教师已加入此空间") from None
        return member_view(target, payload.role)

    @router.patch('/workspaces/{workspace_id}/members/{user_id}')
    def change_member(workspace_id: int, user_id: int, payload: RoleChange, db: Session = Depends(get_db), user: User = Depends(strict_teacher)):
        require_workspace(db, user, workspace_id, manage=True)
        member = db.scalar(select(WorkspaceMember).where(WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == user_id))
        if not member: raise HTTPException(404, "可修改的成员不存在")
        member.role = payload.role; db.commit()
        return member_view(db.get(User, user_id), member.role)

    @router.delete('/workspaces/{workspace_id}/members/{user_id}', status_code=204)
    def remove_member(workspace_id: int, user_id: int, db: Session = Depends(get_db), user: User = Depends(strict_teacher)):
        require_workspace(db, user, workspace_id, manage=True)
        result = db.execute(delete(WorkspaceMember).where(WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == user_id))
        if not result.rowcount: raise HTTPException(404, "可移除的成员不存在")
        db.commit()

    @router.get('/workspaces/{workspace_id}/invitations')
    def invitations(workspace_id: int, db: Session = Depends(get_db), user: User = Depends(strict_teacher)):
        workspace = require_workspace(db, user, workspace_id, write=True)
        query = select(SharedInvitation).where(SharedInvitation.workspace_id == workspace_id)
        if workspace.owner_id != user.id: query = query.where(SharedInvitation.account_role != 'teacher')
        return [invitation_view(row) for row in db.scalars(query.order_by(SharedInvitation.id.desc()))]

    @router.post('/workspaces/{workspace_id}/invitations', status_code=201)
    def invite(workspace_id: int, payload: InviteCreate, db: Session = Depends(get_db), user: User = Depends(strict_teacher)):
        result = create_invitation(db, user, workspace_id, account_role='teacher', member_role=payload.memberRole, expires_in_hours=payload.expiresInHours)
        db.commit(); return result

    @router.delete('/invitations/{invitation_id}', status_code=204)
    def revoke(invitation_id: int, db: Session = Depends(get_db), user: User = Depends(strict_teacher)):
        invitation = db.get(SharedInvitation, invitation_id)
        if not invitation: raise HTTPException(404, "邀请不存在")
        require_workspace(db, user, invitation.workspace_id, write=True, manage=invitation.account_role == 'teacher')
        claimed = db.execute(update(SharedInvitation).where(SharedInvitation.id == invitation_id,
            SharedInvitation.used_at.is_(None)).values(revoked=True))
        if not claimed.rowcount: raise HTTPException(409, "邀请已使用；请管理对应成员或家庭关联")
        db.commit()

    @router.post('/invitations/inspect')
    def inspect_invitation(payload: InviteAccept, db: Session = Depends(get_db)):
        invitation = available_invitation(db, payload.code)
        return {"accountRole": invitation.account_role, "memberRole": invitation.member_role,
                "workspaceName": db.get(TeacherWorkspace, invitation.workspace_id).name, "expiresAt": iso(invitation.expires_at)}

    @router.post('/invitations/register', status_code=201)
    def register(payload: InviteRegister, db: Session = Depends(get_db)):
        invitation = available_invitation(db, payload.code)
        if db.scalar(select(User.id).where(User.username == payload.username)):
            raise HTTPException(409, "用户名已存在，请登录已有账号接受邀请，或选择其他用户名")
        user = User(username=payload.username, name=payload.name, role=invitation.account_role,
                    password_hash=PASSWORDS.hash(payload.password))
        try:
            db.add(user); db.flush(); redeem_invitation(db, invitation, user); db.commit()
        except IntegrityError:
            db.rollback(); raise HTTPException(409, "用户名或邀请状态已改变，请刷新后重试") from None
        return login_result(user)

    @router.post('/invitations/accept')
    def accept(payload: InviteAccept, db: Session = Depends(get_db), user: User = Depends(strict_user)):
        invitation = available_invitation(db, payload.code)
        try:
            redeem_invitation(db, invitation, user); db.commit()
        except IntegrityError:
            db.rollback(); raise HTTPException(409, "邀请或成员状态已改变，请刷新后重试") from None
        return login_result(user)

    @router.get('/workspaces/{workspace_id}/files')
    def files(workspace_id: int, db: Session = Depends(get_db), user: User = Depends(strict_teacher)):
        require_workspace(db, user, workspace_id)
        return [file_view(db, f) for f in db.scalars(select(SharedFile).where(SharedFile.workspace_id == workspace_id).order_by(SharedFile.id.desc()))]

    @router.post('/workspaces/{workspace_id}/files', status_code=201)
    def create_file(workspace_id: int, payload: FileCreate, db: Session = Depends(get_db), user: User = Depends(strict_teacher)):
        require_workspace(db, user, workspace_id, write=True)
        content, mime = decode_upload(payload)
        file = SharedFile(workspace_id=workspace_id, title=payload.title.strip(), revision=1)
        if not file.title: raise HTTPException(422, "文件标题不能为空")
        db.add(file); db.flush()
        return append_version(db, root, file, user, content, payload.filename, mime, payload.note)

    @router.post('/workspaces/{workspace_id}/files/import', status_code=201)
    def import_file(workspace_id: int, payload: FileImport, db: Session = Depends(get_db), user: User = Depends(strict_teacher)):
        require_workspace(db, user, workspace_id, write=True)
        try: path, metadata = artifact_path(user.id, payload.artifactId)
        except ArtifactNotFound: raise HTTPException(404, "本人课件不存在或不可读取") from None
        if path.stat().st_size > MAX_BYTES:
            raise HTTPException(422, "共享课件不能超过20MB，请先精简图片或拆分文件")
        content = path.read_bytes()
        filename = metadata.get('filename') or '共享课件.pptx'
        mime = validate_file(filename, content)
        title = (payload.title or metadata.get('title') or '共享课件').strip()[:120]
        file = SharedFile(workspace_id=workspace_id, title=title, revision=1)
        db.add(file); db.flush()
        return append_version(db, root, file, user, content, filename, mime, payload.note, source=payload.artifactId)

    @router.get('/files/{file_id}')
    def get_file(file_id: int, db: Session = Depends(get_db), user: User = Depends(strict_teacher)):
        return file_view(db, require_file(db, user, file_id), detail=True)

    @router.post('/files/{file_id}/versions')
    def upload_version(file_id: int, payload: VersionCreate, db: Session = Depends(get_db), user: User = Depends(strict_teacher)):
        file = require_file(db, user, file_id, write=True)
        content, mime = decode_upload(payload)
        advance(db, file, payload.baseRevision)
        return append_version(db, root, file, user, content, payload.filename, mime, payload.note)

    @router.post('/files/{file_id}/restore')
    def restore(file_id: int, payload: Restore, db: Session = Depends(get_db), user: User = Depends(strict_teacher)):
        file = require_file(db, user, file_id, write=True)
        version = db.scalar(select(SharedFileVersion).where(SharedFileVersion.file_id == file.id, SharedFileVersion.revision == payload.sourceRevision))
        if not version: raise HTTPException(404, "历史版本不存在")
        path = file_path(root, file.workspace_id, version.storage_key)
        if not path.is_file(): raise HTTPException(404, "历史文件不存在")
        content = path.read_bytes()
        if sha256(content).hexdigest() != version.sha256: raise HTTPException(409, "历史文件校验失败，请联系维护者")
        advance(db, file, payload.baseRevision)
        return append_version(db, root, file, user, content, version.filename, version.mime_type,
                              payload.note or f'恢复自v{version.revision}', restored=version.revision)

    @router.get('/files/{file_id}/versions/{revision}/download')
    def download(file_id: int, revision: int, db: Session = Depends(get_db), user: User = Depends(strict_teacher)):
        file = require_file(db, user, file_id)
        version = db.scalar(select(SharedFileVersion).where(SharedFileVersion.file_id == file.id, SharedFileVersion.revision == revision))
        if not version: raise HTTPException(404, "历史版本不存在")
        path = file_path(root, file.workspace_id, version.storage_key)
        if not path.is_file(): raise HTTPException(404, "文件不存在")
        return FileResponse(path, filename=version.filename, media_type=version.mime_type,
                            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    @router.post('/files/{file_id}/comments', status_code=201)
    def comment(file_id: int, payload: CommentCreate, db: Session = Depends(get_db), user: User = Depends(strict_teacher)):
        file = require_file(db, user, file_id, write=True)
        if not payload.content.strip(): raise HTTPException(422, "评论不能为空")
        if not db.scalar(select(SharedFileVersion.id).where(SharedFileVersion.file_id == file.id, SharedFileVersion.revision == payload.revision)):
            raise HTTPException(404, "评论对应版本不存在")
        entry = SharedFileComment(file_id=file.id, revision=payload.revision, author_id=user.id, content=payload.content.strip())
        db.add(entry); db.commit()
        return comment_view(db, entry)

    return router
