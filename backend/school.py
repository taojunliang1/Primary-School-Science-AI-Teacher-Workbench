"""Invitation-scoped homework workflow with private evidence and published feedback."""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import re
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import Field, StringConstraints, model_validator
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .collaboration import create_invitation, require_workspace
from .diagnosis import Photo, normalize_photo, remove_photos
from .homework_ai import Strict, ReviewContent, draft_review, validate_review, class_advice
from .models import SchoolClass, Student, User
from .school_models import (FamilyStudentLink, HomeworkAssignment, HomeworkSubmission,
    HomeworkReview, HomeworkFeedback, HomeworkAcknowledgement, HomeworkComment, ClassAnalysisSuggestion)
from .subjects import get_subject

StableId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,48}$")]
Rev = Annotated[int, Field(ge=0, le=2147483647, strict=True)]


class ClassInput(Strict):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    grade: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=24)]


class StudentInput(Strict):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    groupName: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""


class FamilyInvite(Strict):
    accountRole: Literal["parent", "student"]
    expiresInHours: Annotated[int, Field(ge=1, le=168, strict=True)] = 72


class KnowledgePoint(Strict):
    id: StableId
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class Question(Strict):
    id: StableId
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    referenceAnswer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    knowledgePointIds: Annotated[list[StableId], Field(min_length=1, max_length=10)]


class AssignmentInput(Strict):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    instructions: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] = ""
    subjectId: str = "primary-science"
    dueAt: datetime | None = None
    knowledgePoints: Annotated[list[KnowledgePoint], Field(min_length=1, max_length=20)]
    questions: Annotated[list[Question], Field(min_length=1, max_length=12)]

    @model_validator(mode="after")
    def check_definition(self):
        get_subject(self.subjectId)
        points = {p.id for p in self.knowledgePoints}
        if len(points) != len(self.knowledgePoints) or len({q.id for q in self.questions}) != len(self.questions):
            raise ValueError("知识点和题目id不能重复")
        if any(len(set(q.knowledgePointIds)) != len(q.knowledgePointIds) or not set(q.knowledgePointIds) <= points for q in self.questions):
            raise ValueError("每题必须关联已定义的知识点，不能重复")
        if self.dueAt and self.dueAt.tzinfo is None:
            raise ValueError("截止时间需要包含时区")
        return self


class AssignmentUpdate(AssignmentInput):
    revision: Rev


class VersionInput(Strict):
    revision: Rev


class SubmissionInput(Strict):
    text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=10000)] = ""
    images: Annotated[list[Photo], Field(max_length=2)] = Field(default_factory=list)
    aiConsent: bool = False

    @model_validator(mode="after")
    def has_evidence(self):
        if not self.text and not self.images:
            raise ValueError("请填写作业文字或添加照片")
        return self


class AIReviewInput(VersionInput):
    consent: Literal[True]


class PublishReview(ReviewContent):
    revision: Rev
    publish: Literal[True]


class CommentInput(Strict):
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)]


class AnalysisInput(Strict):
    basis: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


def timestamp(value):
    return value.replace(tzinfo=timezone.utc).isoformat() if value else None


def missing():
    raise HTTPException(404, "找不到记录或没有访问权限")


def conflict():
    raise HTTPException(409, "内容或权限已变化，请刷新后重新核对")


def require_class(db, user, class_id, *, write=False):
    if user is None:
        missing()
    classroom = db.get(SchoolClass, class_id)
    if not classroom or classroom.workspace_id is None:
        missing()
    require_workspace(db, user, classroom.workspace_id, write=write)
    return classroom


def require_student(db, user, student_id, *, write=False):
    if user is None:
        missing()
    student = db.get(Student, student_id)
    if not student:
        missing()
    if user.role == "teacher":
        require_class(db, user, student.class_id, write=write)
    elif user.role in {"parent", "student"}:
        if not db.scalar(select(FamilyStudentLink.id).where(FamilyStudentLink.student_id == student_id, FamilyStudentLink.user_id == user.id)):
            missing()
    else:
        missing()
    return student


def require_assignment(db, user, assignment_id, *, write=False):
    if user is None:
        missing()
    assignment = db.get(HomeworkAssignment, assignment_id)
    if not assignment:
        missing()
    if user.role == "teacher":
        require_class(db, user, assignment.class_id, write=write)
    elif user.role in {"parent", "student"} and not write:
        linked = db.scalar(select(Student.id).join(FamilyStudentLink).where(Student.class_id == assignment.class_id,
            FamilyStudentLink.user_id == user.id))
        if not linked or assignment.status != "published":
            missing()
    else:
        missing()
    return assignment


def require_submission(db, user, submission_id, *, write=False):
    submission = db.get(HomeworkSubmission, submission_id)
    if not submission:
        missing()
    student = require_student(db, user, submission.student_id, write=write)
    assignment = require_assignment(db, user, submission.assignment_id, write=write and user.role == "teacher")
    if student.class_id != assignment.class_id:
        missing()
    return submission, assignment


def class_view(row):
    return {"id": row.id, "workspaceId": row.workspace_id, "name": row.class_name, "grade": row.grade, "studentCount": row.student_count}


def student_view(row):
    return {"id": row.id, "classId": row.class_id, "name": row.name, "groupName": row.group_name or ""}


def assignment_values(payload):
    return {"title": payload.title, "instructions": payload.instructions, "subject_id": payload.subjectId,
            "due_at": payload.dueAt.astimezone(timezone.utc).replace(tzinfo=None) if payload.dueAt else None,
            "knowledge_points": [p.model_dump() for p in payload.knowledgePoints], "questions": [q.model_dump() for q in payload.questions]}


def validate_class_knowledge_points(db, class_id, points, exclude_assignment_id=None):
    # The JSON catalog spans assignments, so serialize its validation with the
    # class row instead of introducing an independently drifting catalog table.
    # A no-op write also takes a real lock on SQLite. The following locking read
    # sees current committed definitions under MySQL REPEATABLE READ.
    db.execute(update(SchoolClass).where(SchoolClass.id == class_id).values(class_name=SchoolClass.class_name))
    query = select(HomeworkAssignment.knowledge_points).where(HomeworkAssignment.class_id == class_id)
    if exclude_assignment_id is not None:
        query = query.where(HomeworkAssignment.id != exclude_assignment_id)
    requested = {point.id: point.label for point in points}
    for existing in db.scalars(query.with_for_update()):
        for point in existing:
            if point["id"] in requested and requested[point["id"]] != point["label"]:
                raise HTTPException(422, f"知识点编号“{point['id']}”已用于“{point['label']}”，请复用原知识点名称或更换编号。")


def assignment_view(row, teacher=True):
    questions = deepcopy(row.questions)
    if not teacher:
        for question in questions:
            question.pop("referenceAnswer", None)
    return {"id": row.id, "classId": row.class_id, "revision": row.revision, "status": row.status,
            "title": row.title, "instructions": row.instructions, "subjectId": row.subject_id,
            "dueAt": timestamp(row.due_at), "createdAt": timestamp(row.created_at),
            "knowledgePoints": row.knowledge_points, "questions": questions}


def feedback_view(db, row):
    if row is None:
        return None
    author = db.get(User, row.author_id)
    acknowledgements = db.execute(select(HomeworkAcknowledgement, User).join(User, User.id == HomeworkAcknowledgement.user_id)
        .where(HomeworkAcknowledgement.feedback_id == row.id).order_by(HomeworkAcknowledgement.id)).all()
    return {"id": row.id, "revision": row.revision, "content": row.content, "createdAt": timestamp(row.created_at),
            "authorName": author.name, "acknowledgements": [{"userId": u.id, "name": u.name, "createdAt": timestamp(a.created_at)} for a,u in acknowledgements]}


def submission_view(db, user, row):
    feedback = db.scalar(select(HomeworkFeedback).where(HomeworkFeedback.submission_id == row.id).order_by(HomeworkFeedback.revision.desc()).limit(1))
    result = {"id": row.id, "assignmentId": row.assignment_id, "studentId": row.student_id,
              "studentName": db.get(Student, row.student_id).name, "attempt": row.attempt, "text": row.text,
              "aiConsent": row.ai_consent, "createdAt": timestamp(row.created_at), "feedback": feedback_view(db, feedback),
              "images": [{**meta, "url": f"/api/v1/school/submissions/{row.id}/images/{meta['index']}"} for meta in row.images]}
    if user.role == "teacher":
        review = db.scalar(select(HomeworkReview).where(HomeworkReview.submission_id == row.id))
        result["review"] = {"revision": review.revision if review else 0, "content": review.content if review else None,
                            "publishedRevision": review.published_revision if review else None}
    return result


def photo_directory(ppt_master, storage_id):
    if not re.fullmatch(r"[a-f0-9]{32}", storage_id):
        missing()
    root = (ppt_master.artifact_dir / ".homework-photos").resolve()
    directory = (root / storage_id).resolve()
    if root not in directory.parents:
        missing()
    return directory


def latest_submission(db, submission):
    # Use the same student lock as submission creation, so a newer attempt cannot
    # land between this check and feedback publication. Locking reads see the
    # current committed row under MySQL REPEATABLE READ as well.
    db.execute(update(Student).where(Student.id == submission.student_id).values(group_name=Student.group_name))
    latest = db.scalar(select(HomeworkSubmission.attempt).where(HomeworkSubmission.assignment_id == submission.assignment_id,
        HomeworkSubmission.student_id == submission.student_id).order_by(HomeworkSubmission.attempt.desc()).limit(1).with_for_update())
    if latest != submission.attempt:
        raise HTTPException(409, "学生已有更新的提交，请查看最新作业；历史反馈仍保留")


def write_review(db, submission_id, revision, content, *, publish=False, author_id=None):
    existing = db.scalar(select(HomeworkReview).where(HomeworkReview.submission_id == submission_id))
    if (existing.revision if existing else 0) != revision:
        conflict()
    values = {"revision": revision + 1, "content": content}
    if publish:
        values["published_revision"] = revision + 1
    if existing:
        changed = db.execute(update(HomeworkReview).where(HomeworkReview.id == existing.id, HomeworkReview.revision == revision).values(**values))
        if changed.rowcount != 1:
            conflict()
    else:
        db.add(HomeworkReview(submission_id=submission_id, **values))
    if publish:
        db.add(HomeworkFeedback(submission_id=submission_id, revision=revision + 1, content=content, author_id=author_id))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "另一位教师已更新批改，请刷新") from exc
    db.expire_all()


def aggregate(db, class_id, student_id=None):
    students = list(db.scalars(select(Student).where(Student.class_id == class_id)))
    if student_id is not None:
        students = [s for s in students if s.id == student_id]
    student_ids = {s.id for s in students}
    assignments = list(db.scalars(select(HomeworkAssignment).where(HomeworkAssignment.class_id == class_id, HomeworkAssignment.status == "published")))
    definitions = {a.id: a for a in assignments}
    latest = {}
    if definitions and student_ids:
        for sub in db.scalars(select(HomeworkSubmission).where(HomeworkSubmission.assignment_id.in_(definitions),
                HomeworkSubmission.student_id.in_(student_ids)).order_by(HomeworkSubmission.attempt.desc())):
            latest.setdefault((sub.assignment_id, sub.student_id), sub)
    points, submitted, reviewed, unreviewed, evidence_basis = {}, set(), set(), set(), []
    for assignment in assignments:
        for point in assignment.knowledge_points:
            points.setdefault(point["id"], {"id": point["id"], "label": point["label"], "states": {}, "reviewedAssignments":set(), "weakAssignments":set()})
    # Each student contributes once per knowledge point, even across attempts/questions/assignments.
    priority = {"correct": 1, "insufficient": 2, "partial": 3, "incorrect": 4}
    for (assignment_id, sid), sub in latest.items():
        submitted.add(sid)
        assignment = definitions[assignment_id]
        feedback = db.scalar(select(HomeworkFeedback).where(HomeworkFeedback.submission_id == sub.id).order_by(HomeworkFeedback.revision.desc()).limit(1))
        evidence_basis.append([sub.id, feedback.id if feedback else None])
        questions = {q["id"]: q for q in assignment.questions}
        if not feedback:
            unreviewed.add(sid)
            for point in {p for q in assignment.questions for p in q["knowledgePointIds"]}:
                points[point]["states"].setdefault(sid, set()).add("unreviewed")
            continue
        reviewed.add(sid)
        per_point = {}
        for row in feedback.content["results"]:
            for point in questions[row["questionId"]]["knowledgePointIds"]:
                if priority[row["status"]] > priority.get(per_point.get(point), 0):
                    per_point[point] = row["status"]
        for point, status in per_point.items():
            points[point]["states"].setdefault(sid, set()).add(status)
            points[point]["reviewedAssignments"].add(assignment_id)
            if status in {"partial","incorrect"}:
                points[point]["weakAssignments"].add(assignment_id)
    result_points = []
    for p in points.values():
        states = list(p["states"].values())
        result_points.append({"id": p["id"], "label": p["label"],
            "weakStudents": sum(bool(s & {"partial", "incorrect"}) for s in states),
            "correctStudents": sum("correct" in s and not s & {"partial", "incorrect", "insufficient"} for s in states),
            "insufficientStudents": sum("insufficient" in s and not s & {"partial", "incorrect"} for s in states),
            "unreviewedStudents": sum("unreviewed" in s for s in states)})
        if student_id is not None:
            result_points[-1].update(weakAssignments=len(p["weakAssignments"]), reviewedAssignments=len(p["reviewedAssignments"]))
    raw_basis = {"students": sorted(student_ids), "definitions": [(a.id, a.revision, a.questions, a.knowledge_points) for a in assignments], "feedback": sorted(evidence_basis)}
    basis = hashlib.sha256(json.dumps(raw_basis, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    suggestion = db.get(ClassAnalysisSuggestion, class_id) if student_id is None else None
    return {"basis": basis, "totalStudents": len(students), "submittedStudents": len(submitted),
            "reviewedStudents": len(reviewed), "unreviewedStudents": len(unreviewed),
            "knowledgePoints": result_points, "suggestions": suggestion.content if suggestion and suggestion.basis == basis else None}


def build_school_router(get_db, strict_user, key, ppt_master):
    def private_response(response: Response):
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"

    router = APIRouter(prefix="/school", tags=["家校协同"], dependencies=[Depends(private_response)])
    DB = Annotated[Session, Depends(get_db)]
    Account = Annotated[User, Depends(strict_user)]

    @router.get("/workspaces/{workspace_id}/classes")
    def classes(workspace_id: int, db: DB, user: Account):
        require_workspace(db, user, workspace_id)
        return [class_view(c) for c in db.scalars(select(SchoolClass).where(SchoolClass.workspace_id == workspace_id).order_by(SchoolClass.id))]

    @router.post("/workspaces/{workspace_id}/classes", status_code=201)
    def create_class(workspace_id: int, payload: ClassInput, db: DB, user: Account):
        workspace = require_workspace(db, user, workspace_id, write=True)
        row = SchoolClass(workspace_id=workspace_id, user_id=workspace.owner_id, class_name=payload.name, grade=payload.grade, student_count=0)
        db.add(row); db.commit(); db.refresh(row)
        return class_view(row)

    @router.get("/classes/{class_id}/students")
    def students(class_id: int, db: DB, user: Account):
        require_class(db, user, class_id)
        return [student_view(s) for s in db.scalars(select(Student).where(Student.class_id == class_id).order_by(Student.id))]

    @router.post("/classes/{class_id}/students", status_code=201)
    def create_student(class_id: int, payload: StudentInput, db: DB, user: Account):
        require_class(db, user, class_id, write=True)
        row = Student(class_id=class_id, name=payload.name, group_name=payload.groupName)
        db.add(row)
        db.execute(update(SchoolClass).where(SchoolClass.id == class_id).values(student_count=SchoolClass.student_count + 1))
        db.commit(); db.refresh(row)
        return student_view(row)

    @router.post("/students/{student_id}/invitations", status_code=201)
    def invite_family(student_id: int, payload: FamilyInvite, db: DB, user: Account):
        student = require_student(db, user, student_id, write=True)
        classroom = require_class(db, user, student.class_id, write=True)
        result = create_invitation(db, user, classroom.workspace_id, account_role=payload.accountRole,
            student_id=student_id, expires_in_hours=payload.expiresInHours)
        db.commit()
        return result

    @router.get("/students/{student_id}/family-links")
    def family_links(student_id: int, db: DB, user: Account):
        student = require_student(db, user, student_id)
        require_class(db, user, student.class_id)
        return [{"userId": u.id, "name": u.name, "relationship": link.relationship} for link,u in db.execute(
            select(FamilyStudentLink, User).join(User, User.id == FamilyStudentLink.user_id).where(FamilyStudentLink.student_id == student_id))]

    @router.delete("/students/{student_id}/family-links/{user_id}", status_code=204)
    def revoke_family(student_id: int, user_id: int, db: DB, user: Account):
        student = require_student(db, user, student_id, write=True)
        require_class(db, user, student.class_id, write=True)
        db.execute(delete(FamilyStudentLink).where(FamilyStudentLink.student_id == student_id, FamilyStudentLink.user_id == user_id)); db.commit()
        return Response(status_code=204)

    @router.get("/family/students")
    def my_students(db: DB, user: Account):
        if user.role not in {"parent", "student"}:
            missing()
        records = db.execute(select(Student, FamilyStudentLink, SchoolClass).join(FamilyStudentLink, FamilyStudentLink.student_id == Student.id)
            .join(SchoolClass, SchoolClass.id == Student.class_id).where(FamilyStudentLink.user_id == user.id).order_by(Student.id)).all()
        return [{**student_view(s), "className": c.class_name, "relationship": link.relationship} for s,link,c in records]

    @router.get("/classes/{class_id}/assignments")
    def class_assignments(class_id: int, db: DB, user: Account):
        require_class(db, user, class_id)
        return [assignment_view(a) for a in db.scalars(select(HomeworkAssignment).where(HomeworkAssignment.class_id == class_id).order_by(HomeworkAssignment.id.desc()))]

    @router.get("/students/{student_id}/assignments")
    def student_assignments(student_id: int, db: DB, user: Account):
        student = require_student(db, user, student_id)
        query = select(HomeworkAssignment).where(HomeworkAssignment.class_id == student.class_id)
        if user.role != "teacher":
            query = query.where(HomeworkAssignment.status == "published")
        return [assignment_view(a, user.role == "teacher") for a in db.scalars(query.order_by(HomeworkAssignment.id.desc()))]

    @router.post("/classes/{class_id}/assignments", status_code=201)
    def create_assignment(class_id: int, payload: AssignmentInput, db: DB, user: Account):
        require_class(db, user, class_id, write=True)
        validate_class_knowledge_points(db,class_id,payload.knowledgePoints)
        row = HomeworkAssignment(class_id=class_id, author_id=user.id, **assignment_values(payload))
        db.add(row); db.commit(); db.refresh(row)
        return assignment_view(row)

    @router.get("/assignments/{assignment_id}")
    def read_assignment(assignment_id: int, db: DB, user: Account):
        return assignment_view(require_assignment(db, user, assignment_id), user.role == "teacher")

    @router.put("/assignments/{assignment_id}")
    def edit_assignment(assignment_id: int, payload: AssignmentUpdate, db: DB, user: Account):
        row = require_assignment(db, user, assignment_id, write=True)
        if row.status != "draft":
            raise HTTPException(409, "已发布作业保持原题与答案不变，请新建作业")
        validate_class_knowledge_points(db,row.class_id,payload.knowledgePoints,assignment_id)
        changed = db.execute(update(HomeworkAssignment).where(HomeworkAssignment.id == assignment_id,
            HomeworkAssignment.revision == payload.revision, HomeworkAssignment.status == "draft").values(**assignment_values(payload), revision=payload.revision+1))
        if changed.rowcount != 1: conflict()
        db.commit(); db.refresh(row)
        return assignment_view(row)

    @router.post("/assignments/{assignment_id}/publish")
    def publish_assignment(assignment_id: int, payload: VersionInput, db: DB, user: Account):
        row = require_assignment(db, user, assignment_id, write=True)
        changed = db.execute(update(HomeworkAssignment).where(HomeworkAssignment.id == assignment_id,
            HomeworkAssignment.revision == payload.revision, HomeworkAssignment.status == "draft").values(status="published", revision=payload.revision+1))
        if changed.rowcount != 1: conflict()
        db.commit(); db.refresh(row)
        return assignment_view(row)

    def check_student_assignment(db, user, student_id, assignment_id, write=False):
        student = require_student(db, user, student_id, write=write)
        assignment = require_assignment(db, user, assignment_id)
        if student.class_id != assignment.class_id or assignment.status != "published":
            missing()
        return student, assignment

    @router.get("/students/{student_id}/assignments/{assignment_id}/submissions")
    def attempts(student_id: int, assignment_id: int, db: DB, user: Account):
        check_student_assignment(db, user, student_id, assignment_id)
        return [submission_view(db,user,s) for s in db.scalars(select(HomeworkSubmission).where(HomeworkSubmission.student_id == student_id,
            HomeworkSubmission.assignment_id == assignment_id).order_by(HomeworkSubmission.attempt.desc()))]

    @router.post("/students/{student_id}/assignments/{assignment_id}/submissions", status_code=201)
    def submit(student_id: int, assignment_id: int, payload: SubmissionInput, db: DB, user: Account):
        check_student_assignment(db, user, student_id, assignment_id, write=True)
        images = [normalize_photo(p) for p in payload.images]
        # Serialize attempts for this student on MySQL; unique constraint guards other engines too.
        db.execute(update(Student).where(Student.id == student_id).values(group_name=Student.group_name))
        attempt = (db.scalar(select(HomeworkSubmission.attempt).where(HomeworkSubmission.student_id == student_id,
            HomeworkSubmission.assignment_id == assignment_id).order_by(HomeworkSubmission.attempt.desc()).limit(1).with_for_update()) or 0) + 1
        row = HomeworkSubmission(assignment_id=assignment_id, student_id=student_id, author_id=user.id,
            attempt=attempt, text=payload.text, ai_consent=payload.aiConsent, storage_id=uuid.uuid4().hex,
            images=[{"index": i, "width": w, "height": h} for i,(_,w,h) in enumerate(images,1)])
        directory = photo_directory(ppt_master, row.storage_id)
        try:
            db.add(row); db.flush()
            if images:
                directory.mkdir(parents=True, exist_ok=False)
                for i,(raw,_,_) in enumerate(images,1):
                    (directory / f"{i}.jpg").write_bytes(raw)
            db.commit(); db.refresh(row)
        except Exception as exc:
            db.rollback(); remove_photos(directory, len(images))
            if isinstance(exc, IntegrityError):
                raise HTTPException(409, "作业刚刚收到另一份提交，请刷新查看") from exc
            if isinstance(exc, OSError):
                raise HTTPException(503, "照片存储暂不可用，未创建提交记录") from exc
            raise
        return submission_view(db,user,row)

    @router.get("/assignments/{assignment_id}/submissions")
    def teacher_submissions(assignment_id: int, db: DB, user: Account):
        row = require_assignment(db,user,assignment_id)
        require_class(db,user,row.class_id)
        return [submission_view(db,user,s) for s in db.scalars(select(HomeworkSubmission).where(HomeworkSubmission.assignment_id == assignment_id).order_by(HomeworkSubmission.id.desc()))]

    @router.get("/submissions/{submission_id}")
    def read_submission(submission_id: int, db: DB, user: Account):
        row,_ = require_submission(db,user,submission_id)
        return submission_view(db,user,row)

    @router.get("/submissions/{submission_id}/images/{index}")
    def image(submission_id: int, index: int, db: DB, user: Account):
        row,_ = require_submission(db,user,submission_id)
        if index not in {m["index"] for m in row.images}: missing()
        path = photo_directory(ppt_master,row.storage_id) / f"{index}.jpg"
        if not path.is_file(): missing()
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control":"private, no-store", "X-Content-Type-Options":"nosniff"})

    @router.post("/submissions/{submission_id}/ai-review")
    async def ai_review(submission_id: int, payload: AIReviewInput, db: DB, user: Account):
        if user.role != "teacher": missing()
        row,assignment = require_submission(db,user,submission_id,write=True)
        if not row.ai_consent:
            raise HTTPException(409, "提交者尚未同意AI处理本次作业，请人工批改，或由提交者重新授权提交")
        latest_submission(db,row)
        review = db.scalar(select(HomeworkReview).where(HomeworkReview.submission_id == submission_id))
        if (review.revision if review else 0) != payload.revision: conflict()
        try:
            photos = [(photo_directory(ppt_master,row.storage_id) / f"{m['index']}.jpg").read_bytes() for m in row.images]
        except OSError as exc:
            raise HTTPException(409, "照片已不可用，请补交或人工核对") from exc
        snapshot = {"text":row.text,"questions":deepcopy(assignment.questions),"subject":assignment.subject_id,
                    "assignmentRevision":assignment.revision,"assignmentId":assignment.id}
        user_id = user.id
        db.close()
        content = await draft_review(key,snapshot["subject"],snapshot["questions"],snapshot["text"],photos)
        user = db.get(User,user_id)
        if user is None or user.role != "teacher":
            missing()
        row,assignment = require_submission(db,user,submission_id,write=True)
        latest_submission(db,row)
        if assignment.revision != snapshot["assignmentRevision"]: conflict()
        write_review(db,submission_id,payload.revision,content)
        return submission_view(db,user,db.get(HomeworkSubmission,submission_id))

    @router.put("/submissions/{submission_id}/review")
    def confirm_review(submission_id: int, payload: PublishReview, db: DB, user: Account):
        if user.role != "teacher": missing()
        row,assignment = require_submission(db,user,submission_id,write=True)
        latest_submission(db,row)
        content = ReviewContent.model_validate({k:getattr(payload,k) for k in ReviewContent.model_fields})
        validate_review(content,row.text,len(row.images),assignment.questions)
        write_review(db,submission_id,payload.revision,content.model_dump(),publish=True,author_id=user.id)
        return submission_view(db,user,db.get(HomeworkSubmission,submission_id))

    @router.get("/submissions/{submission_id}/feedback-versions")
    def versions(submission_id: int, db: DB, user: Account):
        require_submission(db,user,submission_id)
        return [feedback_view(db,f) for f in db.scalars(select(HomeworkFeedback).where(HomeworkFeedback.submission_id == submission_id).order_by(HomeworkFeedback.revision.desc()))]

    @router.post("/feedback/{feedback_id}/ack")
    def acknowledge(feedback_id: int, db: DB, user: Account):
        if user.role not in {"parent","student"}: missing()
        row = db.get(HomeworkFeedback,feedback_id)
        if not row: missing()
        require_submission(db,user,row.submission_id)
        if not db.scalar(select(HomeworkAcknowledgement.id).where(HomeworkAcknowledgement.feedback_id == feedback_id,HomeworkAcknowledgement.user_id == user.id)):
            db.add(HomeworkAcknowledgement(feedback_id=feedback_id,user_id=user.id))
            try: db.commit()
            except IntegrityError: db.rollback()
        return feedback_view(db,db.get(HomeworkFeedback,feedback_id))

    @router.get("/submissions/{submission_id}/comments")
    def comments(submission_id: int, db: DB, user: Account):
        require_submission(db,user,submission_id)
        return [{"id":c.id,"content":c.content,"authorName":a.name,"authorRole":a.role,"createdAt":timestamp(c.created_at)} for c,a in db.execute(
            select(HomeworkComment,User).join(User,User.id == HomeworkComment.author_id).where(HomeworkComment.submission_id == submission_id).order_by(HomeworkComment.id))]

    @router.post("/submissions/{submission_id}/comments", status_code=201)
    def comment(submission_id: int, payload: CommentInput, db: DB, user: Account):
        require_submission(db,user,submission_id,write=True)
        row = HomeworkComment(submission_id=submission_id,author_id=user.id,content=payload.content)
        db.add(row);db.commit();db.refresh(row)
        return {"id":row.id,"content":row.content,"authorName":user.name,"authorRole":user.role,"createdAt":timestamp(row.created_at)}

    @router.get("/classes/{class_id}/analysis")
    def class_analysis(class_id: int, db: DB, user: Account):
        require_class(db,user,class_id)
        return aggregate(db,class_id)

    @router.get("/students/{student_id}/analysis")
    def child_analysis(student_id: int, db: DB, user: Account):
        student = require_student(db,user,student_id)
        return aggregate(db,student.class_id,student_id)

    @router.post("/classes/{class_id}/analysis/ai")
    async def analyze_class(class_id: int, payload: AnalysisInput, db: DB, user: Account):
        require_class(db,user,class_id,write=True)
        report = aggregate(db,class_id)
        if report["basis"] != payload.basis: conflict()
        if not report["reviewedStudents"]:
            raise HTTPException(409, "尚无教师发布的批改证据，请先核对并发布反馈")
        user_id = user.id
        db.close()
        content = await class_advice(key,{k:v for k,v in report.items() if k not in {"basis","suggestions"}})
        user = db.get(User,user_id)
        require_class(db,user,class_id,write=True)
        if aggregate(db,class_id)["basis"] != payload.basis: conflict()
        record = db.get(ClassAnalysisSuggestion,class_id)
        if record:
            record.basis=payload.basis;record.content=content
        else:
            db.add(ClassAnalysisSuggestion(class_id=class_id,basis=payload.basis,content=content))
        try: db.commit()
        except IntegrityError as exc:
            db.rollback(); raise HTTPException(409,"其他教师已更新讲评建议，请刷新") from exc
        return {"basis":payload.basis,**content}

    return router
