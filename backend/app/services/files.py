import hashlib
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from fastapi import HTTPException
from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Chunk, Document, ProcessingJob, uid
from app.repositories import validate_scope
from app.schemas import DocumentEdit
from app.services.extraction import FILE_TYPES, InvalidDocument, validate_file

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class StoredFile:
    key: str
    filename: str
    file_type: str
    checksum: str


def storage_path(key: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", key):
        raise ValueError("Invalid storage key")
    return settings().storage_dir / "originals" / key


def cleanup(key: str):
    try:
        storage_path(key).unlink(missing_ok=True)
    except OSError:
        log.warning("storage_cleanup_failed", extra={"storage_key": key})


def upload_scope(
    subject_id: str,
    chapter_id: str | None,
    topic_id: str | None,
    title: str,
    filename: str,
) -> DocumentEdit:
    inferred = filename.replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0][:180]
    return DocumentEdit(
        subject_id=subject_id,
        chapter_id=chapter_id,
        topic_id=topic_id,
        title=title.strip() or inferred.strip() or "Study material",
    )


def save_original(file: BinaryIO, filename: str, *, max_mb: int | None = None) -> StoredFile:
    name = filename.replace("\\", "/").split("/")[-1].strip()
    kind = Path(name).suffix.lower().lstrip(".")
    if kind not in FILE_TYPES:
        raise HTTPException(415, "Choose a PDF, DOCX, PPTX or TXT file.")
    name = re.sub(r"[\x00-\x1f\x7f]", "", name)
    name = f"{Path(name).stem[:230]}.{kind}"
    key = uid()
    path = storage_path(key)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    limit_mb = settings().max_upload_mb if max_mb is None else max_mb
    maximum = limit_mb * 1024 * 1024
    checksum = hashlib.sha256()
    size = 0
    success = False
    try:
        with open(path, "xb", opener=_private_opener) as target:
            while block := file.read(1024 * 1024):
                size += len(block)
                if size > maximum:
                    raise HTTPException(413, f"Each file must be at most {limit_mb} MB.")
                checksum.update(block)
                target.write(block)
        if not size:
            raise HTTPException(422, "This file is empty.")
        validate_file(path, kind)
        success = True
        return StoredFile(key, name, kind, checksum.hexdigest())
    except InvalidDocument as exc:
        raise HTTPException(422, str(exc)) from None
    finally:
        if not success:
            cleanup(key)


def _private_opener(path, flags):
    import os

    return os.open(path, flags, 0o600)


def queue_revision(db: Session, doc: Document):
    db.execute(
        update(ProcessingJob)
        .where(
            ProcessingJob.document_id == doc.id,
            ProcessingJob.status.in_(("queued", "processing")),
        )
        .values(status="cancelled", lease=None)
    )
    db.execute(delete(Chunk).where(Chunk.document_id == doc.id))
    doc.version += 1
    doc.status, doc.error, doc.details = "queued", None, {}
    db.add(ProcessingJob(document_id=doc.id, version=doc.version))


def save_document(
    db: Session,
    scope: DocumentEdit,
    file: StoredFile,
    document: Document | None = None,
    *,
    owner_id: str | None = None,
    shared: bool = False,
):
    previous_key = document.storage_key if document else None
    try:
        validate_scope(db, scope)
        if document is None:
            document = Document(
                **scope.model_dump(),
                storage_key=file.key,
                filename=file.filename,
                file_type=file.file_type,
                checksum=file.checksum,
                owner_id=owner_id,
                shared=shared,
            )
            db.add(document)
            db.flush()
            db.add(ProcessingJob(document_id=document.id, version=document.version))
        else:
            document.title = scope.title
            document.storage_key = file.key
            document.filename = file.filename
            document.file_type = file.file_type
            document.checksum = file.checksum
            queue_revision(db, document)
        db.commit()
    except IntegrityError:
        db.rollback()
        cleanup(file.key)
        message = (
            "You already uploaded this file in this subject."
            if owner_id
            else "This file already exists in this subject."
        )
        raise HTTPException(409, message) from None
    except Exception:
        cleanup(file.key)
        raise
    if previous_key:
        cleanup(previous_key)
    return document


def delete_document(db: Session, document: Document):
    key = document.storage_key
    db.delete(document)
    db.commit()
    cleanup(key)
