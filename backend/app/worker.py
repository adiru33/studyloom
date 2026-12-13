import logging
from dataclasses import dataclass
from datetime import timedelta
from itertools import batched

from celery import Celery
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import sessions
from app.models import Chunk, Document, LoginSession, ProcessingJob, now, uid
from app.services.community import notify_classmates
from app.services.extraction import InvalidDocument, Unit, extract
from app.services.files import storage_path
from app.services.providers import ProviderUnavailable, embeddings

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 3
LEASE = timedelta(minutes=12)

celery = Celery("studyloom", broker=settings().redis_url)
celery.conf.update(
    accept_content=["json"],
    task_serializer="json",
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_time_limit=600,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 900},
    beat_schedule={
        "dispatch-processing": {"task": "studyloom.dispatch", "schedule": 5.0},
        "purge-expired-sessions": {"task": "studyloom.prune_sessions", "schedule": 3600.0},
    },
)


def chunks_for(units: list[Unit]) -> list[Unit]:
    cfg = settings()
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=cfg.chunk_size,
        chunk_overlap=cfg.chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    return [
        Unit(text, unit.page, unit.section)
        for unit in units
        for text in splitter.split_text(unit.text)
        if any(character.isalnum() for character in text)
    ]


@dataclass(frozen=True)
class Work:
    job_id: str
    document_id: str
    storage_key: str
    file_type: str
    lease: str
    version: int


def lock_pair(db: Session, document_id: str, job_id: str):
    doc = db.get(Document, document_id, with_for_update=True)
    job = db.get(ProcessingJob, job_id, with_for_update=True) if doc else None
    return doc, job


def claim(job_id: str) -> Work | None:
    with sessions()() as db:
        document_id = db.scalar(select(ProcessingJob.document_id).where(ProcessingJob.id == job_id))
        if not document_id:
            return None
        doc, job = lock_pair(db, document_id, job_id)
        if not job or job.version != doc.version or job.status not in {"queued", "processing"}:
            return None
        due = db.scalar(
            select(ProcessingJob.id).where(
                ProcessingJob.id == job_id,
                ProcessingJob.available_at <= now(),
            )
        )
        if not due:
            return None
        if job.attempts >= MAX_ATTEMPTS:
            job.status = doc.status = "failed"
            job.error = doc.error = "The worker timed out. Reprocess the document to try again."
            job.lease = None
            db.commit()
            return None
        job.status = doc.status = "processing"
        job.attempts += 1
        job.lease, job.available_at = uid(), now() + LEASE
        work = Work(job.id, doc.id, doc.storage_key, doc.file_type, job.lease, doc.version)
        db.commit()
        return work


def active_job(db: Session, work: Work):
    doc, job = lock_pair(db, work.document_id, work.job_id)
    if (
        job
        and job.lease == work.lease
        and doc.version == work.version
        and job.status == "processing"
    ):
        return doc, job
    return None


def process_job(job_id: str):
    work = claim(job_id)
    if not work:
        return
    try:
        units, meta = extract(storage_path(work.storage_key), work.file_type)
        chunks = chunks_for(units)
        if not chunks:
            raise InvalidDocument("No usable text was found in this document.")
        provider = embeddings()
        vectors = [
            vector
            for batch in batched(chunks, 24)
            for vector in provider.embed([chunk.text for chunk in batch])
        ]
        revision = settings().embedding_revision
        with sessions()() as db:
            if pair := active_job(db, work):
                doc, job = pair
                db.execute(delete(Chunk).where(Chunk.document_id == doc.id))
                db.add_all(
                    [
                        Chunk(
                            document_id=doc.id,
                            ordinal=index,
                            text=chunk.text,
                            page=chunk.page,
                            section=chunk.section,
                            embedding=vector,
                            embedding_revision=revision,
                        )
                        for index, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True))
                    ]
                )
                doc.details = {**meta, "chunks": len(chunks)}
                doc.status = job.status = "ready"
                job.lease = job.error = doc.error = None
                notify_classmates(db, doc)
                db.commit()
                log.info("document_ready", extra={"document_id": doc.id})
    except Exception as exc:
        retryable = not isinstance(exc, InvalidDocument)
        if isinstance(exc, (InvalidDocument, ProviderUnavailable)):
            message = str(exc)
        else:
            message = "Document processing was interrupted. Reprocess the file to try again."
        with sessions()() as db:
            if pair := active_job(db, work):
                doc, job = pair
                retry = retryable and job.attempts < MAX_ATTEMPTS
                job.lease = None
                job.status = doc.status = "queued" if retry else "failed"
                job.available_at = now() + timedelta(seconds=15 * 2 ** (job.attempts - 1))
                job.dispatch_after = job.available_at
                job.error = doc.error = message[:400]
                db.commit()
                log.warning(
                    "document_processing_error",
                    extra={
                        "document_id": doc.id,
                        "error_type": type(exc).__name__,
                        "will_retry": retry,
                    },
                )


@celery.task(name="studyloom.process")
def process(job_id: str):
    process_job(job_id)


@celery.task(name="studyloom.dispatch")
def dispatch():
    with sessions()() as db:
        current = now()
        jobs = db.scalars(
            select(ProcessingJob)
            .where(
                ProcessingJob.status.in_(("queued", "processing")),
                ProcessingJob.available_at <= current,
                ProcessingJob.dispatch_after <= current,
            )
            .order_by(ProcessingJob.available_at)
            .limit(50)
            .with_for_update(skip_locked=True)
        ).all()
        for job in jobs:
            process.delay(job.id)
            job.dispatch_after = current + timedelta(minutes=5)
        db.commit()


@celery.task(name="studyloom.prune_sessions")
def prune_sessions():
    with sessions()() as db:
        db.execute(delete(LoginSession).where(LoginSession.expires_at <= now()))
        db.commit()
