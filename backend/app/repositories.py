from fastapi import HTTPException
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models import Assignment, Chapter, Document, MaterialAssignment, Subject, Topic, User
from app.schemas import Scope


def require_record(db: Session, model, key: str):
    record = db.get(model, key)
    if record is None:
        raise HTTPException(404, "This item is unavailable.")
    return record


def validate_scope(db: Session, scope: Scope):
    subject = require_record(db, Subject, scope.subject_id)
    if scope.chapter_id:
        chapter = require_record(db, Chapter, scope.chapter_id)
        if chapter.subject_id != subject.id:
            raise HTTPException(422, "Select a chapter in this subject.")
    if scope.topic_id:
        topic = require_record(db, Topic, scope.topic_id)
        if topic.chapter_id != scope.chapter_id:
            raise HTTPException(422, "Select a topic in this chapter.")
    return subject


def for_student(student_id: str):
    return (
        select(Document)
        .join(
            Assignment,
            and_(
                Assignment.subject_id == Document.subject_id,
                Assignment.student_id == student_id,
            ),
        )
        .outerjoin(
            MaterialAssignment,
            and_(
                MaterialAssignment.document_id == Document.id,
                MaterialAssignment.student_id == student_id,
            ),
        )
        .where(
            Document.status == "ready",
            or_(Assignment.all_materials.is_(True), MaterialAssignment.document_id.is_not(None)),
        )
    )


def assigned_subject(db: Session, student_id: str, subject_id: str):
    if db.get(Assignment, (student_id, subject_id)) is None:
        raise HTTPException(404, "This subject is unavailable.")


def available_document(db: Session, user: User, document_id: str) -> Document:
    if user.role == "admin":
        return require_record(db, Document, document_id)
    document = db.scalar(for_student(user.id).where(Document.id == document_id))
    if document is None:
        raise HTTPException(404, "This material is unavailable.")
    return document


def shape(record, *fields: str) -> dict:
    return {name: getattr(record, name) for name in fields}


def document_view(record: Document, admin: bool = False):
    output = shape(
        record,
        "id",
        "created_at",
        "title",
        "filename",
        "file_type",
        "subject_id",
        "chapter_id",
        "topic_id",
        "status",
        "details",
        "version",
    )
    if admin:
        output["error"] = record.error
    return output


def catalog_view(db: Session, student_id: str | None = None):
    subjects = select(Subject).order_by(Subject.name)
    documents = select(Document)
    if student_id:
        subjects = subjects.join(Assignment).where(Assignment.student_id == student_id)
        documents = for_student(student_id)
    rows = db.scalars(subjects).all()
    ids = [row.id for row in rows]
    chapters = db.scalars(select(Chapter).where(Chapter.subject_id.in_(ids)).order_by(Chapter.name))
    topics = db.scalars(
        select(Topic).join(Chapter).where(Chapter.subject_id.in_(ids)).order_by(Topic.name)
    )
    topic_map: dict[str, list] = {}
    for topic in topics:
        topic_map.setdefault(topic.chapter_id, []).append(shape(topic, "id", "name"))
    chapter_map: dict[str, list] = {}
    for chapter in chapters:
        chapter_map.setdefault(chapter.subject_id, []).append(
            {
                **shape(chapter, "id", "name"),
                "topics": topic_map.get(chapter.id, []),
            }
        )
    counts: dict[str, int] = {}
    for subject_id in db.scalars(documents.with_only_columns(Document.subject_id)):
        counts[subject_id] = counts.get(subject_id, 0) + 1
    return [
        {
            **shape(subject, "id", "name", "description", "color"),
            "chapters": chapter_map.get(subject.id, []),
            "material_count": counts.get(subject.id, 0),
        }
        for subject in rows
    ]
