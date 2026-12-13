from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from app.models import (
    Assignment,
    Chapter,
    Document,
    MaterialAssignment,
    Message,
    Subject,
    Topic,
    User,
)
from app.repositories import document_view, managed_documents, require_record, shape
from app.schemas import ID, ActiveInput, AssignmentInput, NameInput, SubjectInput
from app.security import Admin, Db, user_view
from app.services.catalog import change_assignment, save_changes, set_student_active, student_record

router = APIRouter(prefix="/admin", tags=["administration"])


@router.get("/overview")
def overview(db: Db, _: Admin):
    states = dict(
        db.execute(
            select(Document.status, func.count())
            .where(managed_documents())
            .group_by(Document.status)
        ).all()
    )
    modes = dict(
        db.execute(
            select(Message.mode, func.count())
            .where(
                Message.role == "assistant",
            )
            .group_by(Message.mode)
        ).all()
    )
    return {
        "subjects": db.scalar(select(func.count()).select_from(Subject)),
        "students": db.scalar(select(func.count()).select_from(User).where(User.role == "student")),
        "documents": sum(states.values()),
        "answers": sum(modes.values()),
        "states": states,
        "modes": modes,
    }


@router.post("/subjects", status_code=201)
def new_subject(data: SubjectInput, db: Db, _: Admin):
    subject = Subject(**data.model_dump())
    db.add(subject)
    save_changes(db, "A subject with this name already exists.")
    return shape(subject, "id", "name", "description", "color")


@router.put("/subjects/{subject_id}")
def edit_subject(subject_id: ID, data: SubjectInput, db: Db, _: Admin):
    subject = require_record(db, Subject, subject_id)
    for key, value in data.model_dump().items():
        setattr(subject, key, value)
    save_changes(db, "A subject with this name already exists.")
    return shape(subject, "id", "name", "description", "color")


@router.post("/subjects/{subject_id}/chapters", status_code=201)
def new_chapter(subject_id: ID, data: NameInput, db: Db, _: Admin):
    require_record(db, Subject, subject_id)
    chapter = Chapter(subject_id=subject_id, name=data.name)
    db.add(chapter)
    save_changes(db, "A chapter with this name already exists.")
    return shape(chapter, "id", "name")


@router.put("/chapters/{chapter_id}")
def edit_chapter(chapter_id: ID, data: NameInput, db: Db, _: Admin):
    chapter = require_record(db, Chapter, chapter_id)
    chapter.name = data.name
    save_changes(db, "A chapter with this name already exists.")
    return shape(chapter, "id", "name")


@router.post("/chapters/{chapter_id}/topics", status_code=201)
def new_topic(chapter_id: ID, data: NameInput, db: Db, _: Admin):
    require_record(db, Chapter, chapter_id)
    topic = Topic(chapter_id=chapter_id, name=data.name)
    db.add(topic)
    save_changes(db, "A topic with this name already exists.")
    return shape(topic, "id", "name")


@router.put("/topics/{topic_id}")
def edit_topic(topic_id: ID, data: NameInput, db: Db, _: Admin):
    topic = require_record(db, Topic, topic_id)
    topic.name = data.name
    save_changes(db, "A topic with this name already exists.")
    return shape(topic, "id", "name")


def remove_category(db: Db, model, field, key: str):
    record = require_record(db, model, key)
    if db.scalar(select(Document.id).where(field == key).limit(1)):
        raise HTTPException(409, "Move or delete the attached documents first.")
    db.delete(record)
    save_changes(db, "Move or delete the attached documents first.")


@router.delete("/subjects/{subject_id}", status_code=204)
def delete_subject(subject_id: ID, db: Db, _: Admin):
    remove_category(db, Subject, Document.subject_id, subject_id)


@router.delete("/chapters/{chapter_id}", status_code=204)
def delete_chapter(chapter_id: ID, db: Db, _: Admin):
    remove_category(db, Chapter, Document.chapter_id, chapter_id)


@router.delete("/topics/{topic_id}", status_code=204)
def delete_topic(topic_id: ID, db: Db, _: Admin):
    remove_category(db, Topic, Document.topic_id, topic_id)


@router.get("/students")
def students(db: Db, _: Admin, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=300)):
    query = (
        select(User)
        .where(User.role == "student")
        .order_by(User.name, User.id)
        .offset(offset)
        .limit(limit)
    )
    return [{**user_view(user), "active": user.active} for user in db.scalars(query)]


@router.patch("/students/{student_id}")
def update_student(student_id: ID, data: ActiveInput, db: Db, _: Admin):
    student = set_student_active(db, student_id, data.active)
    return {**user_view(student), "active": student.active}


@router.get("/students/{student_id}/assignments")
def student_assignments(student_id: ID, db: Db, _: Admin):
    student_record(db, student_id)
    query = select(Assignment).where(Assignment.student_id == student_id)
    materials = db.execute(
        select(Document.subject_id, Document.id)
        .join(MaterialAssignment)
        .where(
            MaterialAssignment.student_id == student_id,
        )
    )
    selected: dict[str, list] = {}
    for subject, document in materials:
        selected.setdefault(subject, []).append(document)
    return [
        {
            **shape(row, "subject_id", "all_materials"),
            "document_ids": selected.get(row.subject_id, []),
        }
        for row in db.scalars(query)
    ]


@router.put("/students/{student_id}/assignments/{subject_id}", status_code=204)
def assign(student_id: ID, subject_id: ID, data: AssignmentInput, db: Db, _: Admin):
    change_assignment(db, student_id, subject_id, data)


@router.delete("/students/{student_id}/assignments/{subject_id}", status_code=204)
def unassign(student_id: ID, subject_id: ID, db: Db, _: Admin):
    change_assignment(db, student_id, subject_id, None)


@router.get("/subjects/{subject_id}/documents")
def subject_documents(subject_id: ID, db: Db, _: Admin):
    require_record(db, Subject, subject_id)
    query = (
        select(Document)
        .where(Document.subject_id == subject_id, Document.owner_id.is_(None))
        .order_by(Document.title)
    )
    return [document_view(doc, admin=True) for doc in db.scalars(query)]
