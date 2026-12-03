from copy import deepcopy
from secrets import token_urlsafe

import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import delete, inspect, select
from sqlalchemy.orm import Session

from backend.config import ROOT, Settings
from backend.database import make_engine
from backend.main import create_app, password_hash
from backend.models import User, SchoolClass, Student
from backend.collaboration_models import TeacherWorkspace, WorkspaceMember
from backend.school_models import FamilyStudentLink, HomeworkReview, HomeworkSubmission
from backend.homework_ai import ReviewContent, validate_review
from backend.tests.test_diagnosis import photo_payload

API = "/api/v1/school"
ASSIGNMENT = {"title":"空气观察作业","instructions":"请独立记录观察","subjectId":"primary-science",
    "knowledgePoints":[{"id":"air","label":"空气占据空间"}],
    "questions":[{"id":"q1","prompt":"纸巾为什么没有湿？","referenceAnswer":"空气占据杯内空间阻挡水进入。","knowledgePointIds":["air"]},
                 {"id":"q2","prompt":"倾斜杯子有什么变化？","referenceAnswer":"空气以气泡逸出后水进入杯内。","knowledgePointIds":["air"]}]}
TEXT = "纸巾没湿是因为空气全部跑掉了。倾斜杯子后看到了气泡。"
CONTENT = {"transcripts":[],"results":[
    {"questionId":"q1","status":"incorrect","source":"text","imageIndex":None,"evidenceQuote":"空气全部跑掉了","location":"","suggestion":"请比较直立与倾斜杯子的记录，重新解释未湿原因。"},
    {"questionId":"q2","status":"correct","source":"text","imageIndex":None,"evidenceQuote":"看到了气泡","location":"","suggestion":"再记录水是否进入杯内。"}],
    "summary":"已有气泡观察，纸巾干湿原因需要结合证据修正。","nextSteps":["比较两种杯子姿态下的记录。"]}


@pytest.fixture
def school_server(tmp_path, monkeypatch):
    url=f"sqlite:///{(tmp_path/'school.sqlite3').as_posix()}"
    monkeypatch.setenv("DATABASE_URL",url)
    monkeypatch.setenv("SKILL_ARTIFACT_DIR",str(tmp_path/'artifacts'))
    monkeypatch.setenv("SKILL_MEDIA_DIR",str(tmp_path/'media'))
    command.upgrade(Config(str(ROOT/'alembic.ini')),"head")
    engine=make_engine(url)
    password=token_urlsafe(18)
    with Session(engine) as db:
        hashed=password_hash.hash(password)
        users={role:User(username="test_"+role,name=role,password_hash=hashed,
            role=role if role in {"parent","student"} else "parent" if role=="other_parent" else "teacher")
            for role in ("owner","editor","viewer","outsider","parent","student","other_parent")}
        db.add_all(users.values());db.flush()
        workspace=TeacherWorkspace(owner_id=users['owner'].id,name="共同教研")
        db.add(workspace);db.flush()
        db.add_all([WorkspaceMember(workspace_id=workspace.id,user_id=users[r].id,role=r) for r in ('editor','viewer')])
        classroom=SchoolClass(user_id=users['owner'].id,workspace_id=workspace.id,class_name="三1班",grade="三年级",student_count=2)
        db.add(classroom);db.flush()
        children=[Student(class_id=classroom.id,name=n,group_name="第一组") for n in ('样例甲','样例乙')]
        db.add_all(children);db.flush()
        for role,child in [('parent',children[0]),('student',children[0]),('other_parent',children[1])]:
            db.add(FamilyStudentLink(user_id=users[role].id,student_id=child.id,relationship=users[role].role))
        ids={r:u.id for r,u in users.items()}
        ids.update(workspace=workspace.id,cl=classroom.id,child=children[0].id,other_child=children[1].id)
        db.commit()
    settings=Settings(url,token_urlsafe(48),serve_frontend=False)
    with TestClient(create_app(settings)) as client:
        headers={}
        for role in users:
            response=client.post('/api/v1/auth/login',json={"username":"test_"+role,"password":password})
            assert response.status_code==200,response.text
            headers[role]={"Authorization":"Bearer "+response.json()['access_token']}
        yield client,headers,ids,engine,tmp_path
    engine.dispose()


def assignment(client,h,ids):
    response=client.post(f"{API}/classes/{ids['cl']}/assignments",headers=h['owner'],json=ASSIGNMENT)
    assert response.status_code==201,response.text
    draft=response.json()
    response=client.post(f"{API}/assignments/{draft['id']}/publish",headers=h['owner'],json={"revision":draft['revision']})
    assert response.status_code==200,response.text
    return response.json()


def submit(client,h,ids,a,**extra):
    response=client.post(f"{API}/students/{ids['child']}/assignments/{a['id']}/submissions",headers=h['parent'],
        json={"text":TEXT,"aiConsent":True,**extra})
    assert response.status_code==201,response.text
    return response.json()


def publish(client,h,s,content=None,revision=0):
    return client.put(f"{API}/submissions/{s['id']}/review",headers=h['owner'],
        json={**(content or CONTENT),"revision":revision,"publish":True})


def test_school_permissions_and_assignment_answers_are_not_exposed(school_server):
    c,h,ids,_,_=school_server
    classes=f"{API}/workspaces/{ids['workspace']}/classes"
    assert c.get(classes).status_code==401
    assert c.get(classes,headers=h['outsider']).status_code==404
    assert c.get(classes,headers=h['parent']).status_code==404
    assert c.get(classes,headers=h['viewer']).status_code==200
    assert c.post(classes,headers=h['viewer'],json={"name":"新班","grade":"三年级"}).status_code==404
    assert c.post(classes,headers=h['editor'],json={"name":"新班","grade":"三年级"}).status_code==201
    created=c.post(f"{API}/classes/{ids['cl']}/assignments",headers=h['editor'],json=ASSIGNMENT).json()
    assert c.get(f"{API}/assignments/{created['id']}",headers=h['parent']).status_code==404
    assert c.get(f"{API}/students/{ids['child']}/assignments",headers=h['parent']).json()==[]
    route=f"{API}/assignments/{created['id']}"
    assert c.put(route,headers=h['owner'],json={**ASSIGNMENT,"revision":999}).status_code==409
    ready=c.post(route+'/publish',headers=h['editor'],json={"revision":1})
    assert ready.status_code==200
    visible=c.get(route,headers=h['parent']).json()
    assert 'referenceAnswer' not in str(visible)
    assert c.put(route,headers=h['owner'],json={**ASSIGNMENT,"revision":2}).status_code==409
    assert c.get(f"{API}/students/{ids['other_child']}/assignments",headers=h['parent']).status_code==404
    assert c.get(f"{API}/family/students",headers=h['student']).json()[0]['id']==ids['child']


def test_private_photos_draft_publish_history_ack_and_comments(school_server,monkeypatch):
    c,h,ids,_,_=school_server
    a=assignment(c,h,ids); s=submit(c,h,ids,a,images=[photo_payload()])
    route=f"{API}/submissions/{s['id']}"
    assert 'review' not in s and s['feedback'] is None
    photo=s['images'][0]['url']
    assert c.get(photo).status_code==401
    assert c.get(photo,headers=h['other_parent']).status_code==404
    assert c.get(photo,headers=h['viewer']).status_code==200
    content={**deepcopy(CONTENT),"transcripts":[{"imageIndex":1,"text":"观察记录","legibility":"clear"}]}
    async def provider(*args,**kw): return deepcopy(content)
    monkeypatch.setattr('backend.homework_ai.request_deepseek_json',provider)
    draft=c.post(route+'/ai-review',headers=h['editor'],json={"revision":0,"consent":True})
    assert draft.status_code==200,draft.text
    assert draft.json()['review']['revision']==1
    hidden=c.get(route,headers=h['parent']).json()
    assert hidden['feedback'] is None and 'review' not in hidden
    assert c.post(route+'/ai-review',headers=h['viewer'],json={"revision":1,"consent":True}).status_code==404
    published=publish(c,h,s,content,1)
    assert published.status_code==200,published.text
    feedback=published.json()['feedback']
    assert feedback['revision']==2 and feedback['createdAt'].endswith('+00:00')
    assert c.post(f"{API}/feedback/{feedback['id']}/ack",headers=h['other_parent']).status_code==404
    for _ in range(2):
        ack=c.post(f"{API}/feedback/{feedback['id']}/ack",headers=h['parent']); assert ack.status_code==200
    assert len(ack.json()['acknowledgements'])==1
    assert c.post(route+'/comments',headers=h['parent'],json={"content":"已陪孩子补充观察。"}).status_code==201
    assert c.post(route+'/comments',headers=h['viewer'],json={"content":"不应写入"}).status_code==404
    assert c.get(route+'/comments',headers=h['other_parent']).status_code==404
    assert c.get(route+'/comments',headers=h['owner']).json()[0]['authorRole']=='parent'
    assert c.post(route+'/ai-review',headers=h['owner'],json={"revision":2,"consent":True}).status_code==200
    assert c.get(route,headers=h['parent']).json()['feedback']['revision']==2
    assert len(c.get(route+'/feedback-versions',headers=h['parent']).json())==1
    assert publish(c,h,s,content,2).status_code==409


@pytest.mark.parametrize('mutation', ['wrong_quote','unknown_question','no_quote','wrong_image','unreadable'])
def test_review_requires_exact_question_and_evidence(mutation):
    body=deepcopy(CONTENT)
    image_count=0
    if mutation=='wrong_quote':body['results'][0]['evidenceQuote']='教师答案不能冒充学生证据'
    elif mutation=='unknown_question':body['results'][0]['questionId']='q9'
    elif mutation=='no_quote':body['results'][0]['evidenceQuote']=''
    else:
        image_count=2
        body['transcripts']=[{"imageIndex":1,"text":"空气全部跑掉了","legibility":"unreadable" if mutation=='unreadable' else 'clear'},
                            {"imageIndex":2,"text":"第二张无此答案","legibility":"clear"}]
        body['results'][0].update(source='image',imageIndex=2 if mutation=='wrong_image' else 1,location='下半部')
    with pytest.raises(HTTPException) as caught:
        validate_review(ReviewContent(**body),TEXT,image_count,ASSIGNMENT['questions'])
    assert caught.value.status_code==422


def test_latest_attempt_statistics_dedupe_and_new_attempt_invalidates_old(school_server,monkeypatch):
    c,h,ids,_,_=school_server
    a=assignment(c,h,ids); first=submit(c,h,ids,a)
    assert publish(c,h,first).status_code==200
    report=c.get(f"{API}/classes/{ids['cl']}/analysis",headers=h['owner']).json()
    assert report['knowledgePoints'][0]['weakStudents']==1 # two questions do not count twice
    assert report['knowledgePoints'][0]['correctStudents']==0
    second=submit(c,h,ids,a)
    assert second['attempt']==2
    assert publish(c,h,first,revision=1).status_code==409
    changed=c.get(f"{API}/classes/{ids['cl']}/analysis",headers=h['owner']).json()
    assert changed['basis']!=report['basis'] and changed['knowledgePoints'][0]['weakStudents']==0
    assert changed['unreviewedStudents']==1
    assert c.get(f"{API}/submissions/{first['id']}",headers=h['parent']).json()['feedback'] is not None
    assert publish(c,h,second).status_code==200
    third=assignment(c,h,ids); another=submit(c,h,ids,third)
    assert publish(c,h,another).status_code==200
    final=c.get(f"{API}/classes/{ids['cl']}/analysis",headers=h['owner']).json()
    assert final['knowledgePoints'][0]['weakStudents']==1
    assert final['submittedStudents']==1 and final['totalStudents']==2
    personal=c.get(f"{API}/students/{ids['child']}/analysis",headers=h['parent']).json()
    assert personal['totalStudents']==1 and personal['suggestions'] is None
    assert personal['knowledgePoints'][0]['weakAssignments']==2
    assert personal['knowledgePoints'][0]['reviewedAssignments']==2
    assert c.get(f"{API}/classes/{ids['cl']}/analysis",headers=h['parent']).status_code==404
    advice_prompts=[]
    async def advice(*args,**kw):
        advice_prompts.append(args[2])
        return {"summary":"空气解释需要补充证据","activities":[{"knowledgePointId":"air","title":"比较两杯","steps":["预测再观察"]}],"familyGuidance":["请孩子先描述看到什么"]}
    monkeypatch.setattr('backend.homework_ai.request_deepseek_json',advice)
    assert c.post(f"{API}/classes/{ids['cl']}/analysis/ai",headers=h['owner'],json={"basis":report['basis']}).status_code==409
    response=c.post(f"{API}/classes/{ids['cl']}/analysis/ai",headers=h['owner'],json={"basis":final['basis']})
    assert response.status_code==200,response.text
    assert '并非对学生的正式结论' in response.json()['reviewNotice']
    assert '不说明缺失原因' in advice_prompts[0][0]['content']
    assert '练习量不足' in advice_prompts[0][0]['content']
    assert '一次改变的因素' in advice_prompts[0][0]['content']
    assert '样例甲' not in advice_prompts[0][1]['content'] and 'referenceAnswer' not in advice_prompts[0][1]['content']
    assert c.get(f"{API}/students/{ids['child']}/analysis",headers=h['parent']).json()['suggestions'] is None


def test_consent_invalid_provider_and_recheck_revoked_membership(school_server,monkeypatch):
    c,h,ids,engine,_=school_server
    a=assignment(c,h,ids); s=submit(c,h,ids,a,aiConsent=False)
    async def forbidden(*args,**kw):raise AssertionError('provider must not be called')
    monkeypatch.setattr('backend.homework_ai.request_deepseek_json',forbidden)
    route=f"{API}/submissions/{s['id']}/ai-review"
    assert c.post(route,headers=h['owner'],json={"revision":0,"consent":True}).status_code==409
    s=submit(c,h,ids,a)
    route=f"{API}/submissions/{s['id']}/ai-review"
    async def invalid(*args,**kw):
        value=deepcopy(CONTENT);value['results'][0]['evidenceQuote']='虚构引文';return value
    monkeypatch.setattr('backend.homework_ai.request_deepseek_json',invalid)
    assert c.post(route,headers=h['owner'],json={"revision":0,"consent":True}).status_code==502
    async def revoke(*args,**kw):
        with Session(engine) as db:
            db.execute(delete(WorkspaceMember).where(WorkspaceMember.user_id==ids['editor']));db.commit()
        return deepcopy(CONTENT)
    monkeypatch.setattr('backend.homework_ai.request_deepseek_json',revoke)
    assert c.post(route,headers=h['editor'],json={"revision":0,"consent":True}).status_code==404
    with Session(engine) as db: assert db.scalar(select(HomeworkReview)) is None


def test_ai_response_cannot_overwrite_new_submission(school_server,monkeypatch):
    c,h,ids,engine,_=school_server
    a=assignment(c,h,ids); s=submit(c,h,ids,a)
    async def provider(*args,**kw):
        with Session(engine) as db:
            db.add(HomeworkSubmission(assignment_id=a['id'],student_id=ids['child'],author_id=ids['parent'],
                attempt=2,text=TEXT,images=[],storage_id='a'*32,ai_consent=True));db.commit()
        return deepcopy(CONTENT)
    monkeypatch.setattr('backend.homework_ai.request_deepseek_json',provider)
    response=c.post(f"{API}/submissions/{s['id']}/ai-review",headers=h['owner'],json={"revision":0,"consent":True})
    assert response.status_code==409,response.text
    with Session(engine) as db: assert db.scalar(select(HomeworkReview)) is None


def test_family_invitation_revocation_and_downgrade_guards(school_server):
    c,h,ids,engine,_=school_server
    route=f"{API}/students/{ids['child']}/invitations"
    assert c.post(route,headers=h['viewer'],json={"accountRole":"parent"}).status_code==404
    invitation=c.post(route,headers=h['editor'],json={"accountRole":"parent"})
    assert invitation.status_code==201,invitation.text
    assert invitation.headers['cache-control']=='private, no-store'
    assert invitation.json()['code']
    a=assignment(c,h,ids);s=submit(c,h,ids,a)
    assert c.delete(f"{API}/students/{ids['child']}/family-links/{ids['parent']}",headers=h['owner']).status_code==204
    assert c.get(f"{API}/submissions/{s['id']}",headers=h['parent']).status_code==404
    with pytest.raises(RuntimeError,match='另一数据库'):
        command.downgrade(Config(str(ROOT/'alembic.ini')),'0006')
    assert 'homework_submissions' in inspect(engine).get_table_names()


@pytest.mark.parametrize('mutation',['deleted','family_role'])
def test_changed_ai_operator_is_denied_after_provider_returns(school_server,monkeypatch,mutation):
    c,h,ids,engine,_=school_server
    a=assignment(c,h,ids);s=submit(c,h,ids,a)
    async def provider(*args,**kwargs):
        with Session(engine) as db:
            if mutation=='deleted':
                db.execute(delete(User).where(User.id==ids['editor']))
            else:
                db.get(User,ids['editor']).role='parent'
                db.add(FamilyStudentLink(user_id=ids['editor'],student_id=ids['child'],relationship='parent'))
            db.commit()
        return deepcopy(CONTENT)
    monkeypatch.setattr('backend.homework_ai.request_deepseek_json',provider)
    response=c.post(f"{API}/submissions/{s['id']}/ai-review",headers=h['editor'],json={"revision":0,"consent":True})
    assert response.status_code==404,response.text
    with Session(engine) as db:assert db.scalar(select(HomeworkReview)) is None


def test_school_migration_matches_metadata(school_server):
    command.check(Config(str(ROOT/'alembic.ini')))


def test_submission_waits_for_teacher_publication_transaction(school_server,monkeypatch):
    from concurrent.futures import ThreadPoolExecutor, TimeoutError
    from threading import Event
    import backend.school as school
    c,h,ids,_,_=school_server
    a=assignment(c,h,ids);s=submit(c,h,ids,a)
    locked,release,arrived=Event(),Event(),Event()
    original_latest=school.latest_submission
    original_student=school.require_student

    def gated_latest(db,submission):
        original_latest(db,submission)
        locked.set()
        assert release.wait(5)

    def observe_submission(db,user,student_id,**kwargs):
        result=original_student(db,user,student_id,**kwargs)
        if user.role=='parent' and kwargs.get('write'):
            arrived.set()
        return result

    monkeypatch.setattr(school,'latest_submission',gated_latest)
    monkeypatch.setattr(school,'require_student',observe_submission)
    with ThreadPoolExecutor(max_workers=2) as pool:
        feedback_future=pool.submit(publish,c,h,s)
        assert locked.wait(5)
        submission_future=pool.submit(c.post,f"{API}/students/{ids['child']}/assignments/{a['id']}/submissions",
            headers=h['parent'],json={"text":TEXT,"aiConsent":True})
        try:
            assert arrived.wait(5)
            with pytest.raises(TimeoutError):submission_future.result(timeout=.2)
        finally:
            release.set()
        assert feedback_future.result(timeout=5).status_code==200
        new=submission_future.result(timeout=5)
        assert new.status_code==201,new.text
        assert new.json()['attempt']==2 and new.json()['feedback'] is None
    assert c.get(f"{API}/submissions/{s['id']}",headers=h['parent']).json()['feedback'] is not None


def test_knowledge_point_conflict_rejected_and_distinct_concepts_stay_separate(school_server):
    c,h,ids,_,_=school_server
    first=assignment(c,h,ids)
    bad=deepcopy(ASSIGNMENT)
    bad['knowledgePoints'][0]['label']='气泡观察'
    route=f"{API}/classes/{ids['cl']}/assignments"
    conflict=c.post(route,headers=h['owner'],json=bad)
    assert conflict.status_code==422,conflict.text
    assert '空气占据空间' in conflict.json()['detail'] and '更换编号' in conflict.json()['detail']
    bad['knowledgePoints'][0]['id']='bubbles'
    for question in bad['questions']:question['knowledgePointIds']=['bubbles']
    second=c.post(route,headers=h['owner'],json=bad)
    assert second.status_code==201,second.text
    second=c.post(f"{API}/assignments/{second.json()['id']}/publish",headers=h['owner'],json={'revision':1}).json()
    for task in [first,second]:assert publish(c,h,submit(c,h,ids,task)).status_code==200
    points=c.get(f"{API}/classes/{ids['cl']}/analysis",headers=h['owner']).json()['knowledgePoints']
    assert {p['id']:p['label'] for p in points}=={'air':'空气占据空间','bubbles':'气泡观察'}
    assert all(p['weakStudents']==1 for p in points)


def test_knowledge_point_validation_includes_drafts_excludes_self_and_is_class_scoped(school_server):
    c,h,ids,_,_=school_server
    route=f"{API}/classes/{ids['cl']}/assignments"
    original=c.post(route,headers=h['owner'],json=ASSIGNMENT).json()
    changed=deepcopy(ASSIGNMENT);changed['knowledgePoints'][0]['label']='空气占据空间与观察'
    edited=c.put(f"{API}/assignments/{original['id']}",headers=h['owner'],json={**changed,'revision':1})
    assert edited.status_code==200,edited.text # self is excluded
    assert c.post(route,headers=h['owner'],json=changed).status_code==201 # exact reuse allowed
    denied=c.put(f"{API}/assignments/{original['id']}",headers=h['owner'],json={**ASSIGNMENT,'revision':2})
    assert denied.status_code==422,denied.text # other draft reserves the label too
    other_class=c.post(f"{API}/workspaces/{ids['workspace']}/classes",headers=h['owner'],json={'name':'四1班','grade':'四年级'}).json()
    assert c.post(f"{API}/classes/{other_class['id']}/assignments",headers=h['owner'],json=ASSIGNMENT).status_code==201
    same_label=deepcopy(changed);same_label['knowledgePoints'][0]['id']='another-air'
    for question in same_label['questions']:question['knowledgePointIds']=['another-air']
    assert c.post(route,headers=h['owner'],json=same_label).status_code==201 # label reuse with new ID is permitted


def test_concurrent_assignment_creation_cannot_redefine_the_same_knowledge_id(school_server,monkeypatch):
    from concurrent.futures import ThreadPoolExecutor, TimeoutError
    from threading import Event
    import backend.school as school
    c,h,ids,_,_=school_server
    first_checked,release,second_arrived=Event(),Event(),Event()
    original=school.validate_class_knowledge_points
    def gated(db,class_id,points,exclude_assignment_id=None):
        if points[0].label=='浮力':second_arrived.set()
        original(db,class_id,points,exclude_assignment_id)
        if points[0].label=='空气占据空间':
            first_checked.set()
            assert release.wait(5)
    monkeypatch.setattr(school,'validate_class_knowledge_points',gated)
    conflicting=deepcopy(ASSIGNMENT);conflicting['knowledgePoints'][0]['label']='浮力'
    route=f"{API}/classes/{ids['cl']}/assignments"
    with ThreadPoolExecutor(max_workers=2) as pool:
        first=pool.submit(c.post,route,headers=h['owner'],json=ASSIGNMENT)
        assert first_checked.wait(5)
        second=pool.submit(c.post,route,headers=h['editor'],json=conflicting)
        try:
            assert second_arrived.wait(5)
            with pytest.raises(TimeoutError):second.result(timeout=.2)
        finally:
            release.set()
        assert first.result(timeout=5).status_code==201
        rejected=second.result(timeout=5)
        assert rejected.status_code==422,rejected.text
    assert len(c.get(route,headers=h['owner']).json())==1
