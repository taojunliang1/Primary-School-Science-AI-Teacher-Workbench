import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from hashlib import sha256
from io import BytesIO
from secrets import token_urlsafe
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from alembic import command
from alembic.config import Config
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.collaboration import build_collaboration_router, validate_file
from backend.collaboration_models import SharedInvitation, WorkspaceMember, utcnow
from backend.config import ROOT
from backend.database import make_engine
from backend.invitations import create_invitation
from backend.models import Base, SchoolClass, Student, User
from backend.school_models import FamilyStudentLink
from backend.skill_runtime.ppt_master import PptMasterService

C = '/api/v1/collaboration'


@pytest.fixture
def sharing(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{(tmp_path / 'sharing.sqlite3').as_posix()}")
    Base.metadata.create_all(engine)
    monkeypatch.setenv('SKILL_ARTIFACT_DIR', str(tmp_path / 'artifacts'))
    with Session(engine) as db:
        for name, role in [('owner', 'teacher'), ('editor', 'teacher'), ('viewer', 'teacher'), ('other', 'teacher'), ('parent', 'parent'), ('student', 'student')]:
            db.add(User(username=name, name=name, role=role, password_hash='unused-test-hash'))
        db.commit()
        ids = {u.username: u.id for u in db.scalars(select(User))}

    def get_db():
        with Session(engine) as db:
            yield db

    def account(authorization: str | None = Header(None), db=Depends(get_db)):
        if not authorization or not authorization.startswith('Bearer fixture-'):
            raise HTTPException(401)
        user = db.get(User, int(authorization.removeprefix('Bearer fixture-')))
        if not user: raise HTTPException(401)
        return user

    def teacher(user=Depends(account)):
        if user.role != 'teacher': raise HTTPException(403)
        return user

    service = PptMasterService(tmp_path / 'artifacts')
    app = FastAPI()
    app.include_router(build_collaboration_router(get_db, teacher, account, service,
                       lambda u: f'fixture-{u.id}'), prefix='/api/v1')
    headers = {name: {'Authorization': f'Bearer fixture-{uid}'} for name, uid in ids.items()}
    with TestClient(app) as client:
        workspace = client.post(C + '/workspaces', headers=headers['owner'], json={'name': '合成协作验收'}).json()
        for name, role in [('editor', 'editor'), ('viewer', 'viewer')]:
            result = client.post(f"{C}/workspaces/{workspace['id']}/members", headers=headers['owner'], json={'username': name, 'role': role})
            assert result.status_code == 201, result.text
        yield client, engine, headers, ids, workspace['id'], service
    engine.dispose()


def invitation(client, headers, workspace, role='editor'):
    response = client.post(f'{C}/workspaces/{workspace}/invitations', headers=headers,
                           json={'memberRole': role})
    assert response.status_code == 201, response.text
    return response.json()


def upload(text='第一版', **extra):
    return {'filename': '教研记录.txt', 'contentBase64': base64.b64encode(text.encode()).decode(), **extra}


def test_invitation_registration_single_use_revocation_expiry_and_existing_account(sharing):
    client, engine, h, ids, wid, _ = sharing
    invite = invitation(client, h['owner'], wid)
    preview = client.post(C + '/invitations/inspect', json={'code': invite['code']})
    assert preview.status_code == 200 and preview.json()['accountRole'] == 'teacher'
    assert preview.headers['cache-control'] == 'no-store'
    assert set(preview.json()) == {'accountRole', 'memberRole', 'workspaceName', 'expiresAt'}
    listings = client.get(f'{C}/workspaces/{wid}/invitations', headers=h['owner']).json()
    assert all('code' not in row and 'code_hash' not in row for row in listings)
    with Session(engine) as db:
        stored = db.get(SharedInvitation, invite['id'])
        assert stored.code_hash == sha256(invite['code'].encode()).hexdigest()
    payload = {'code': invite['code'], 'username': 'new_teacher', 'name': '邀请验收教师', 'password': token_urlsafe(18)}
    joined = client.post(C + '/invitations/register', json=payload)
    assert joined.status_code == 201, joined.text
    assert joined.headers['cache-control'] == 'no-store'
    assert joined.json()['user']['role'] == 'teacher'
    assert client.post(C + '/invitations/register', json={**payload, 'username': 'reuse'}).status_code == 404
    new_headers = {'Authorization': 'Bearer ' + joined.json()['access_token']}
    assert client.get(C + '/workspaces', headers=new_headers).json()[0]['role'] == 'editor'
    revoked = invitation(client, h['owner'], wid)
    assert client.delete(f"{C}/invitations/{revoked['id']}", headers=h['owner']).status_code == 204
    assert client.post(C + '/invitations/accept', headers=h['other'], json={'code': revoked['code']}).status_code == 404
    expired = invitation(client, h['owner'], wid)
    with Session(engine) as db:
        db.get(SharedInvitation, expired['id']).expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    assert client.post(C + '/invitations/inspect', json={'code': expired['code']}).status_code == 404
    valid = invitation(client, h['owner'], wid, 'viewer')
    assert client.post(C + '/invitations/accept', headers=h['parent'], json={'code': valid['code']}).status_code == 409
    accepted = client.post(C + '/invitations/accept', headers=h['other'], json={'code': valid['code']})
    assert accepted.status_code == 200
    assert client.get(C + '/workspaces', headers=h['other']).json()[0]['role'] == 'viewer'


def test_parallel_invitation_claim_creates_only_one_account_and_membership(sharing):
    client, engine, h, _, wid, _ = sharing
    invite = invitation(client, h['owner'], wid)
    def claim(index):
        return client.post(C + '/invitations/register', json={'code': invite['code'],
            'username': f'claim_{index}', 'name': '并发合成账号', 'password': token_urlsafe(18)})
    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(claim, range(2)))
    assert sorted(r.status_code for r in responses) in ([201, 404], [201, 409])
    with Session(engine) as db:
        users = db.scalars(select(User).where(User.username.like('claim_%'))).all()
        assert len(users) == 1
        invitation_row = db.get(SharedInvitation, invite['id'])
        assert invitation_row.used_by == users[0].id


def test_workspace_roles_and_immutable_file_revision_restore_comment(sharing):
    client, _, h, ids, wid, _ = sharing
    route = f'{C}/workspaces/{wid}'
    assert client.get(route + '/files').status_code == 401
    assert client.get(route + '/files', headers=h['parent']).status_code == 403
    assert client.get(route + '/files', headers=h['other']).status_code == 404
    assert client.post(route + '/invitations', headers=h['editor'], json={'memberRole': 'viewer'}).status_code == 404
    assert client.post(route + '/files', headers=h['viewer'], json=upload(title='共享实验')).status_code == 404
    created = client.post(route + '/files', headers=h['editor'], json=upload(title='共享实验'))
    assert created.status_code == 201, created.text
    file = created.json(); endpoint = f"{C}/files/{file['id']}"
    assert file['revision'] == 1
    old = client.get(endpoint + '/versions/1/download', headers=h['viewer'])
    assert old.content == '第一版'.encode() and old.headers['cache-control'] == 'no-store'
    assert old.headers['x-content-type-options'] == 'nosniff'
    updated = client.post(endpoint + '/versions', headers=h['editor'], json=upload('第二版', baseRevision=1, note='修改实验步骤'))
    assert updated.status_code == 200 and updated.json()['revision'] == 2
    assert client.post(endpoint + '/versions', headers=h['owner'], json=upload('过期修改', baseRevision=1)).status_code == 409
    assert client.post(endpoint + '/comments', headers=h['viewer'], json={'revision': 1, 'content': '不能写'}).status_code == 404
    assert client.post(endpoint + '/comments', headers=h['editor'], json={'revision': 1, 'content': '建议核对接线'}).status_code == 201
    restored = client.post(endpoint + '/restore', headers=h['owner'], json={'baseRevision': 2, 'sourceRevision': 1})
    assert restored.status_code == 200 and restored.json()['revision'] == 3
    assert [v['revision'] for v in restored.json()['versions']] == [3, 2, 1]
    assert restored.json()['versions'][0]['restoredFromRevision'] == 1
    assert restored.json()['comments'][0]['revision'] == 1
    assert client.get(endpoint + '/versions/1/download', headers=h['viewer']).content == old.content
    assert client.get(endpoint + '/versions/3/download', headers=h['owner']).content == old.content
    assert client.get(endpoint + '/versions/2/download', headers=h['owner']).content == '第二版'.encode()
    assert client.get(endpoint + '/versions/1/download', headers=h['other']).status_code == 404
    assert client.delete(route + f"/members/{ids['editor']}", headers=h['owner']).status_code == 204
    assert client.get(endpoint, headers=h['editor']).status_code == 404
    assert client.get(endpoint + '/versions/1/download', headers=h['editor']).status_code == 404


def test_file_format_validation_and_existing_own_courseware_import(sharing):
    client, _, h, ids, wid, service = sharing
    route = f'{C}/workspaces/{wid}/files'
    deck = {'title': '合成低压安全', 'slides': [{'layout': 'content', 'title': '断电接线', 'bullets': ['使用匹配的低压器材']} ]}
    artifact = service.create(deck, ids['owner'])
    invalid = client.post(route, headers=h['owner'], json={**upload(title='坏格式'), 'filename': '伪装.pptx'})
    assert invalid.status_code == 422
    assert client.post(route, headers=h['owner'], json={**upload(title='路径'), 'filename': '../bad.txt'}).status_code == 422
    imported = client.post(route + '/import', headers=h['owner'], json={'artifactId': artifact.artifact_id})
    assert imported.status_code == 201, imported.text
    assert client.post(route + '/import', headers=h['editor'], json={'artifactId': artifact.artifact_id}).status_code == 404
    before = artifact.path.read_bytes()
    assert imported.json()['sha256'] == sha256(before).hexdigest()
    artifact.path.unlink()
    assert client.get(f"{C}/files/{imported.json()['id']}/versions/1/download", headers=h['viewer']).content == before
    with pytest.raises(HTTPException) as bad_pdf:
        validate_file('broken.pdf', b'%PDF-1.7\nbroken')
    assert bad_pdf.value.status_code == 422
    stream = BytesIO()
    with ZipFile(stream, 'w', ZIP_DEFLATED) as archive:
        archive.writestr('[Content_Types].xml', '<Types/>')
        archive.writestr('ppt/presentation.xml', 'a' * 100000)
    with pytest.raises(HTTPException): validate_file('bomb.pptx', stream.getvalue())


def test_family_invitation_roles_scoping_and_removed_inviter(sharing):
    client, engine, h, ids, wid, _ = sharing
    with Session(engine) as db:
        cls = SchoolClass(user_id=ids['owner'], workspace_id=wid, class_name='合成验收班', grade='三年级')
        db.add(cls); db.flush()
        children = [Student(class_id=cls.id, name=f'合成学生{index}') for index in (1, 2)]
        db.add_all(children); db.flush()
        first, second = [c.id for c in children]
        owner = db.get(User, ids['owner']); editor = db.get(User, ids['editor'])
        invite_parent = create_invitation(db, owner, wid, account_role='parent', student_id=first)
        invite_student = create_invitation(db, owner, wid, account_role='student', student_id=first)
        invite_second = create_invitation(db, owner, wid, account_role='student', student_id=second)
        editor_invite = create_invitation(db, editor, wid, account_role='parent', student_id=second)
        db.commit()
    assert client.post(C + '/invitations/accept', headers=h['owner'], json={'code': invite_parent['code']}).status_code == 409
    assert client.post(C + '/invitations/accept', headers=h['parent'], json={'code': invite_parent['code']}).status_code == 200
    assert client.post(C + '/invitations/accept', headers=h['student'], json={'code': invite_student['code']}).status_code == 200
    assert client.post(C + '/invitations/accept', headers=h['student'], json={'code': invite_second['code']}).status_code == 409
    with Session(engine) as db:
        links = db.scalars(select(FamilyStudentLink)).all()
        assert {(link.user_id, link.student_id, link.relationship) for link in links} == {
            (ids['parent'], first, 'parent'), (ids['student'], first, 'student')}
    assert client.delete(f"{C}/workspaces/{wid}/members/{ids['editor']}", headers=h['owner']).status_code == 204
    assert client.post(C + '/invitations/inspect', json={'code': editor_invite['code']}).status_code == 404


def test_concurrent_distinct_student_invites_cannot_link_two_children(sharing):
    client, engine, h, ids, wid, _ = sharing
    with Session(engine) as db:
        cls = SchoolClass(user_id=ids['owner'], workspace_id=wid, class_name='并发合成班', grade='三年级')
        db.add(cls); db.flush()
        invites = []
        for index in range(2):
            child = Student(class_id=cls.id, name=f'合成学生{index}')
            db.add(child); db.flush()
            invites.append(create_invitation(db, db.get(User, ids['owner']), wid,
                account_role='student', student_id=child.id))
        db.commit()
    def redeem(invite):
        return client.post(C + '/invitations/accept', headers=h['student'], json={'code': invite['code']})
    with ThreadPoolExecutor(max_workers=2) as executor:
        result = list(executor.map(redeem, invites))
    assert sorted(r.status_code for r in result) == [200, 409]
    with Session(engine) as db:
        assert len(db.scalars(select(FamilyStudentLink).where(FamilyStudentLink.user_id == ids['student'])).all()) == 1
        assert len(db.scalars(select(SharedInvitation).where(SharedInvitation.used_by == ids['student'])).all()) == 1


def test_migration_preserves_teacher_role_and_refuses_unsafe_family_downgrade(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'migration.sqlite3').as_posix()}"
    monkeypatch.setenv('DATABASE_URL', url)
    config = Config(str(ROOT / 'alembic.ini'))
    command.upgrade(config, '0006')
    engine = make_engine(url)
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO users(username,name,password_hash) VALUES ('old_teacher','原教师','unused')"))
    command.upgrade(config, '0007')
    with engine.begin() as connection:
        assert connection.execute(text("SELECT role FROM users WHERE username='old_teacher'")).scalar() == 'teacher'
        connection.execute(text("INSERT INTO users(username,name,password_hash,role) VALUES ('family','合成家长','unused','parent')"))
    with pytest.raises(RuntimeError, match='权限升级'):
        command.downgrade(config, '0006')
    with engine.begin() as connection:
        assert connection.execute(text("SELECT role FROM users WHERE username='family'")).scalar() == 'parent'
        connection.execute(text("DELETE FROM users WHERE username='family'"))
    command.downgrade(config, '0006')
    with engine.connect() as connection:
        assert connection.execute(text("SELECT username FROM users")).scalar() == 'old_teacher'
    engine.dispose()
