"""Family accounts must never inherit the legacy single-teacher session."""
from secrets import token_urlsafe

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.collaboration_models import TeacherWorkspace
from backend.config import Settings
from backend.database import make_engine
from backend.main import create_app, password_hash
from backend.models import Base, User


@pytest.fixture
def account_server(tmp_path):
    url = f"sqlite:///{tmp_path / 'accounts.sqlite'}"
    engine = make_engine(url)
    Base.metadata.create_all(engine)
    password = token_urlsafe(20)
    hashed = password_hash.hash(password)
    with Session(engine) as db:
        db.add(User(username="boundary_teacher", name="测试教师", password_hash=hashed, role="teacher"))
        db.commit()
    settings = Settings(url, token_urlsafe(48), serve_frontend=False, auto_login=True)
    with TestClient(create_app(settings)) as client:
        yield client, engine, password
    engine.dispose()


def test_invalid_token_never_falls_back_to_development_teacher(account_server):
    client, _, _ = account_server
    assert client.post('/api/v1/auth/dev-session').status_code == 200
    bad = {'Authorization': 'Bearer invalid-token'}
    assert client.get('/api/v1/auth/me', headers=bad).status_code == 401
    assert client.get('/api/v1/auth/account', headers=bad).status_code == 401
    assert client.get('/api/v1/collaboration/workspaces').status_code == 401
    assert client.get('/api/v1/school/family/students').status_code == 401
    assert client.get('/api/v1/auth/account').status_code == 401


@pytest.mark.parametrize('boundary', ['workspace', 'family'])
def test_multi_user_state_disables_legacy_automatic_access(account_server, boundary):
    client, engine, password = account_server
    with Session(engine) as db:
        if boundary == 'workspace':
            db.add(TeacherWorkspace(owner_id=1, name='受保护教研组'))
        else:
            db.add(User(username='boundary_parent', name='测试家长',
                        password_hash=password_hash.hash(password), role='parent'))
        db.commit()
    assert client.post('/api/v1/auth/dev-session').status_code == 401
    assert client.get('/api/v1/auth/me').status_code == 401
    assert client.get('/api/v1/todos', params={'date': '2026-12-03'}).status_code == 401
    signed_in = client.post('/api/v1/auth/login', json={'username':'boundary_teacher','password':password})
    assert signed_in.status_code == 200
    assert signed_in.json()['user']['role'] == 'teacher'
    auth = {'Authorization': 'Bearer ' + signed_in.json()['access_token']}
    assert client.get('/api/v1/auth/me', headers=auth).status_code == 200


@pytest.mark.parametrize('role', ['parent', 'student'])
def test_family_login_allowed_but_teacher_endpoints_denied(account_server, role):
    client, engine, password = account_server
    with Session(engine) as db:
        db.add(User(username='family_boundary', name='测试家庭账号',
                    password_hash=password_hash.hash(password), role=role))
        db.commit()
    login = client.post('/api/v1/auth/login', json={'username':'family_boundary','password':password})
    assert login.status_code == 200
    assert login.headers['cache-control'] == 'no-store'
    assert login.json()['user']['role'] == role
    auth = {'Authorization': 'Bearer ' + login.json()['access_token']}
    account = client.get('/api/v1/auth/account', headers=auth)
    assert account.status_code == 200 and account.json()['role'] == role
    for route in ['/auth/me', '/todos?date=2026-12-03', '/chat/skills', '/collaboration/workspaces']:
        assert client.get('/api/v1' + route, headers=auth).status_code == 403, route
    assert client.get('/api/v1/school/family/students', headers=auth).json() == []
