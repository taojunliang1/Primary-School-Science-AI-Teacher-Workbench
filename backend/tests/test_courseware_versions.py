"""A teacher can experiment with AI edits without losing previously approved files."""

from copy import deepcopy
from secrets import token_urlsafe

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import MetaData, Table, inspect, select

from backend.config import ROOT
from backend.database import make_engine
from backend.main import create_app, password_hash
from backend.skill_runtime.ppt_master import PptMasterService
from backend.tests.test_prep import DECK, LESSON, LESSONS, prep_server


def test_history_survives_restore_restart_and_failed_edits(prep_server, monkeypatch):
    client, settings, owner, other, files, owner_id = prep_server
    lesson_id = client.post(LESSONS, headers=owner, json=LESSON).json()["id"]
    base = f"{LESSONS}/{lesson_id}"
    versions = base + "/versions"
    deck_url = base + "/deck"
    artifact_id = PptMasterService(files).create(DECK, owner_id, expected_pages=2).artifact_id
    attach = {"artifactId": artifact_id}
    original = client.post(base + "/attach", headers=owner, json=attach).json()
    assert original["revision"] == 1
    assert client.post(base + "/attach", headers=owner, json=attach).json() == original
    file_url = "/api/v1/chat/artifacts/" + artifact_id
    result = client.get(file_url, headers=owner)
    assert result.status_code == 200 and result.content.startswith(b"PK")
    original_file = result.content

    for url in [versions, versions + "/1", file_url]:
        assert client.get(url).status_code == 401
        assert client.get(url, headers=other).status_code == 404
    restore = versions + "/1/restore"
    assert client.post(restore, headers=other, json={"revision": 1}).status_code == 404
    assert client.post(restore, headers=owner, json={"revision": 1}).status_code == 409

    async def provider(*args, **kwargs):
        return {"title": "预测：杯底的纸会湿吗？", "bullets": ["用一句话说说你的理由"]}

    monkeypatch.setattr("backend.prep_ai.request_deepseek_json", provider)
    suggested = client.post(deck_url + "/slides/1/ai-edit", headers=owner,
                            json={"revision": 1, "instruction": "用预测问题引入实验"})
    assert suggested.status_code == 200, suggested.text
    assert [s["revision"] for s in client.get(versions, headers=owner).json()] == [1]
    edit = deepcopy(original["deck"])
    edit["slides"][0] = suggested.json()["slide"]
    save = client.put(deck_url, headers=owner, json={"deck": edit, "revision": 1, "editKind": "ai"})
    assert save.status_code == 200, save.text
    updated = save.json()
    assert updated["revision"] == 2 and updated["artifact"]["id"] != artifact_id
    assert client.post(restore, headers=owner, json={"revision": 1}).status_code == 409
    assert client.get(versions + "/1", headers=owner).json() == original
    assert client.get(versions + "/2", headers=owner).json() == updated
    assert client.get(versions + "/9", headers=owner).status_code == 404

    # A renderer failure after optimistic locking must not produce a phantom revision.
    invalid = deepcopy(edit)
    invalid["slides"][0]["title"] = ""
    assert client.put(deck_url, headers=owner, json={"deck": invalid, "revision": 2}).status_code == 422
    path = files / str(owner_id) / (artifact_id + ".pptx")
    path.rename(path.with_suffix(".held"))
    try:
        assert client.post(restore, headers=owner, json={"revision": 2}).status_code == 409
        assert client.get(deck_url, headers=owner).json() == updated
    finally:
        path.with_suffix(".held").rename(path)
    response = client.post(restore, headers=owner, json={"revision": 2})
    assert response.status_code == 200, response.text
    assert response.json() == {**original, "revision": 3}
    # A retry from the old browser tab cannot restore over the accepted result.
    assert client.post(restore, headers=owner, json={"revision": 2}).status_code == 409
    with TestClient(create_app(settings)) as restarted:
        history = restarted.get(versions, headers=owner).json()
        assert [v["revision"] for v in history] == [3, 2, 1]
        assert all(v["summary"] and v["createdAt"] for v in history)
        assert "AI" in history[1]["summary"] and "1" in history[1]["summary"]
        assert restarted.get(versions + "/2", headers=owner).json() == updated
        assert restarted.get(file_url, headers=owner).content == original_file
        assert restarted.get(deck_url, headers=owner).json() == response.json()


def test_upgrade_preserves_only_traceable_revision_and_downgrade_keeps_head(tmp_path, monkeypatch):
    url = "sqlite:///" + (tmp_path / "old.db").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(ROOT / "alembic.ini"))
    command.upgrade(config, "0003")
    engine = make_engine(url)
    password = token_urlsafe(24)
    # A historical migration fixture must use its actual schema, never today's
    # ORM (which may require columns that were introduced in later revisions).
    metadata = MetaData()
    users = Table("users", metadata, autoload_with=engine)
    lessons = Table("lesson_units", metadata, autoload_with=engine)
    projects = Table("courseware_projects", metadata, autoload_with=engine)
    with engine.begin() as connection:
        user_id = connection.execute(users.insert().values(
            username="before_upgrade", name="示例", password_hash=password_hash.hash(password)
        )).inserted_primary_key[0]
        lesson_id = connection.execute(lessons.insert().values(
            user_id=user_id, **LESSON, objectives="", materials=""
        )).inserted_primary_key[0]
        project_id = connection.execute(projects.insert().values(
            lesson_id=lesson_id, slides_json=DECK, artifact_id="a"*32,
            revision=7, slide_count=2
        )).inserted_primary_key[0]
    command.upgrade(config, "0004")
    versions = Table("courseware_versions", MetaData(), autoload_with=engine)
    with engine.connect() as connection:
        history = connection.execute(select(versions).where(
            versions.c.project_id == project_id)).mappings().all()
        assert [version["revision"] for version in history] == [7]
        assert history[0]["slides_json"] == DECK
        assert history[0]["artifact_id"] == "a"*32
        assert history[0]["slide_count"] == 2
        assert connection.execute(select(versions).where(
            versions.c.project_id == project_id, versions.c.revision == 6)).first() is None
    command.downgrade(config, "0003")
    assert "courseware_versions" not in inspect(engine).get_table_names()
    with engine.connect() as connection:
        project = connection.execute(select(projects).where(
            projects.c.lesson_id == lesson_id)).mappings().one()
        assert (project["revision"], project["slides_json"], project["artifact_id"]) == (7, DECK, "a"*32)
    engine.dispose()
