from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select

from app.config import settings
from app.models import Chunk, Document, ProcessingJob
from app.repositories import (
    assigned_subject,
    available_document,
    catalog_view,
    document_view,
    for_student,
    managed_documents,
)
from app.schemas import ID, DocumentEdit
from app.security import Admin, Current, Db, Student
from app.services.files import (
    delete_document,
    queue_revision,
    save_document,
    save_original,
    storage_path,
    upload_scope,
)

router = APIRouter(tags=["materials"])


@router.get("/catalog")
def catalog(db: Db, user: Current):
    return catalog_view(db, user.id if user.role == "student" else None)


@router.get("/materials")
def materials(db: Db, student: Student, subject_id: ID | None = None):
    query = for_student(student.id)
    if subject_id:
        assigned_subject(db, student.id, subject_id)
        query = query.where(Document.subject_id == subject_id)
    docs = db.scalars(query.order_by(Document.title)).all()
    return [document_view(doc) for doc in docs]


@router.get("/materials/{document_id}/download")
def download(document_id: ID, db: Db, user: Current):
    doc = available_document(db, user, document_id)
    path = storage_path(doc.storage_key)
    if not path.is_file():
        raise HTTPException(404, "The original file is unavailable.")
    return FileResponse(path, filename=doc.filename, media_type="application/octet-stream")


@router.get("/materials/{document_id}/source/{chunk_id}")
def source(document_id: ID, chunk_id: ID, db: Db, user: Current):
    doc = available_document(db, user, document_id)
    selected = db.get(Chunk, chunk_id)
    if selected is None or selected.document_id != doc.id or doc.status != "ready":
        raise HTTPException(404, "This source passage is unavailable.")
    query = select(Chunk.text).where(Chunk.document_id == doc.id)
    if selected.page is not None:
        query = query.where(Chunk.page == selected.page)
    elif selected.section:
        query = query.where(Chunk.section == selected.section)
    else:
        query = query.where(Chunk.id == selected.id)
    passages = db.scalars(query.order_by(Chunk.ordinal).limit(250)).all()
    return {
        "document": document_view(doc),
        "page": selected.page,
        "section": selected.section,
        "passages": passages,
        "excerpt": selected.text,
    }


def lock_document(db: Db, document_id: ID) -> Document:
    document = db.get(Document, document_id, with_for_update=True)
    if document is None or (document.owner_id and not document.shared):
        raise HTTPException(404, "This material is unavailable.")
    return document


def lock_curriculum_document(db: Db, document_id: ID) -> Document:
    document = lock_document(db, document_id)
    if document.owner_id:
        raise HTTPException(409, "Only the author can edit a student upload.")
    return document


@router.get("/admin/documents")
def documents(
    db: Db,
    _: Admin,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
):
    query = (
        select(Document)
        .where(managed_documents())
        .order_by(Document.created_at.desc(), Document.id)
        .offset(offset)
        .limit(limit)
    )
    return [document_view(doc, admin=True) for doc in db.scalars(query)]


@router.get("/admin/documents/config")
def upload_config(_: Admin):
    return {"max_upload_mb": settings().max_upload_mb}


@router.post("/admin/documents", status_code=201)
def upload(
    db: Db,
    _: Admin,
    subject_id: Annotated[ID, Form()],
    file: Annotated[UploadFile, File()],
    chapter_id: Annotated[ID | None, Form()] = None,
    topic_id: Annotated[ID | None, Form()] = None,
    title: Annotated[str, Form(max_length=180)] = "",
):
    filename = file.filename or ""
    scope = upload_scope(subject_id, chapter_id, topic_id, title, filename)
    original = save_original(file.file, filename)
    return document_view(save_document(db, scope, original), admin=True)


@router.put("/admin/documents/{document_id}/content")
def replace(document_id: ID, db: Db, _: Admin, file: Annotated[UploadFile, File()]):
    document = lock_curriculum_document(db, document_id)
    scope = DocumentEdit.model_validate(document, from_attributes=True)
    original = save_original(file.file, file.filename or "")
    return document_view(save_document(db, scope, original, document), admin=True)


@router.patch("/admin/documents/{document_id}")
def organize(document_id: ID, data: DocumentEdit, db: Db, _: Admin):
    from sqlalchemy import delete

    from app.models import MaterialAssignment
    from app.repositories import validate_scope
    from app.services.catalog import save_changes

    document = lock_curriculum_document(db, document_id)
    validate_scope(db, data)
    moved_subject = document.subject_id != data.subject_id
    for key, value in data.model_dump().items():
        setattr(document, key, value)
    if moved_subject:
        db.execute(delete(MaterialAssignment).where(MaterialAssignment.document_id == document.id))
    save_changes(db, "This file already exists in the destination subject.")
    return document_view(document, admin=True)


@router.post("/admin/documents/{document_id}/reprocess")
def reprocess(document_id: ID, db: Db, _: Admin):
    doc = lock_curriculum_document(db, document_id)
    queue_revision(db, doc)
    db.commit()
    return document_view(doc, admin=True)


@router.get("/admin/documents/{document_id}/jobs")
def jobs(document_id: ID, db: Db, _: Admin):
    from app.repositories import shape

    lock_document(db, document_id)
    query = (
        select(ProcessingJob)
        .where(ProcessingJob.document_id == document_id)
        .order_by(
            ProcessingJob.version.desc(),
        )
        .limit(25)
    )
    return [
        shape(job, "id", "version", "status", "attempts", "error", "created_at")
        for job in db.scalars(query)
    ]


@router.delete("/admin/documents/{document_id}", status_code=204)
def remove(document_id: ID, db: Db, _: Admin):
    delete_document(db, lock_document(db, document_id))
