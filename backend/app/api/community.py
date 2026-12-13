from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.config import settings
from app.repositories import assigned_subject, document_view, validate_scope
from app.schemas import ID, NoteVisibility
from app.security import Db, Student, limit
from app.services.community import (
    community_view,
    mark_notification,
    notifications_view,
    owned_note,
    share_note,
    upload_limit,
)
from app.services.files import (
    delete_document,
    queue_revision,
    save_document,
    save_original,
    upload_scope,
)

router = APIRouter(tags=["class notes"])


@router.get("/community")
def notes(db: Db, student: Student, subject_id: ID | None = None):
    return community_view(db, student.id, subject_id)


@router.get("/community/config")
def config(_: Student):
    cfg = settings()
    return {
        "max_upload_mb": min(cfg.max_upload_mb, cfg.student_upload_mb),
        "note_limit": cfg.student_note_limit,
    }


@router.post("/community", status_code=201)
def upload_note(
    db: Db,
    student: Student,
    subject_id: Annotated[ID, Form()],
    file: Annotated[UploadFile, File()],
    chapter_id: Annotated[ID | None, Form()] = None,
    topic_id: Annotated[ID | None, Form()] = None,
    title: Annotated[str, Form(max_length=180)] = "",
    shared: Annotated[bool, Form()] = False,
):
    cfg = settings()
    limit("student_upload", student.id, min(8, cfg.chat_requests_per_minute))
    upload_limit(db, student.id)
    assigned_subject(db, student.id, subject_id)
    scope = upload_scope(subject_id, chapter_id, topic_id, title, file.filename or "")
    validate_scope(db, scope)
    original = save_original(
        file.file, file.filename or "", max_mb=min(cfg.student_upload_mb, cfg.max_upload_mb)
    )
    return document_view(
        save_document(db, scope, original, owner_id=student.id, shared=shared), admin=True
    )


@router.patch("/community/{note_id}/visibility")
def visibility(note_id: ID, data: NoteVisibility, db: Db, student: Student):
    note = owned_note(db, note_id, student.id)
    share_note(db, note, student.id, data.shared)
    return document_view(note, admin=True)


@router.post("/community/{note_id}/retry")
def retry(note_id: ID, db: Db, student: Student):
    limit("student_upload", student.id, min(8, settings().chat_requests_per_minute))
    note = owned_note(db, note_id, student.id)
    assigned_subject(db, student.id, note.subject_id)
    if note.status != "failed":
        raise HTTPException(409, "Only a failed upload can be retried.")
    queue_revision(db, note)
    db.commit()
    return document_view(note, admin=True)


@router.delete("/community/{note_id}", status_code=204)
def delete(note_id: ID, db: Db, student: Student):
    delete_document(db, owned_note(db, note_id, student.id))


@router.get("/notifications")
def inbox(db: Db, student: Student):
    return notifications_view(db, student.id)


@router.put("/notifications/{document_id}/read", status_code=204)
def read_notification(document_id: ID, db: Db, student: Student):
    mark_notification(db, student.id, document_id)
