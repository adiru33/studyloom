from fastapi import HTTPException
from sqlalchemy import func, insert, literal, select
from sqlalchemy.orm import Session, aliased

from app.config import settings
from app.models import Assignment, Document, NoteNotification, Subject, User, now
from app.repositories import assigned_subject, author_can_share, document_view, for_student


def owned_note(db: Session, note_id: str, owner_id: str) -> Document:
    note = db.scalar(
        select(Document)
        .where(
            Document.id == note_id,
            Document.owner_id == owner_id,
        )
        .with_for_update()
    )
    if note is None:
        raise HTTPException(404, "This upload is unavailable.")
    return note


def upload_limit(db: Session, student_id: str):
    # Serialize the limit check and the new upload for this student.
    user = db.get(User, student_id, with_for_update=True, populate_existing=True)
    if not user or not user.active:
        raise HTTPException(403, "Student access is unavailable.")
    maximum = settings().student_note_limit
    count = db.scalar(
        select(func.count()).select_from(Document).where(Document.owner_id == student_id)
    )
    if count >= maximum:
        raise HTTPException(
            409, f"You can keep up to {maximum} uploaded notes. Remove one to upload another."
        )


def share_note(db: Session, note: Document, student_id: str, shared: bool):
    if shared:
        assigned_subject(db, student_id, note.subject_id)
    note.shared = shared
    notify_classmates(db, note)
    db.commit()


def notify_classmates(db: Session, note: Document):
    if not note.owner_id or not note.shared or note.status != "ready":
        return

    # Both publication and ingestion hold the document row lock. Preserve read
    # receipts on reprocessing and when the owner changes visibility again.
    eligible_author = db.scalar(
        select(Document.id).where(
            Document.id == note.id,
            author_can_share(),
        )
    )
    if not eligible_author:
        return
    already_notified = select(NoteNotification.student_id).where(
        NoteNotification.document_id == note.id
    )
    recipients = (
        select(Assignment.student_id, literal(note.id), literal(now()))
        .join(User, User.id == Assignment.student_id)
        .where(
            Assignment.subject_id == note.subject_id,
            Assignment.student_id != note.owner_id,
            User.role == "student",
            User.active.is_(True),
            Assignment.student_id.not_in(already_notified),
        )
    )
    db.execute(
        insert(NoteNotification).from_select(
            ["student_id", "document_id", "created_at"],
            recipients,
            include_defaults=False,
        )
    )


def community_view(db: Session, student_id: str, subject_id: str | None):
    if subject_id:
        assigned_subject(db, student_id, subject_id)
    own = select(Document).where(Document.owner_id == student_id)
    shared = for_student(student_id).where(
        Document.owner_id.is_not(None), Document.owner_id != student_id
    )
    if subject_id:
        own = own.where(Document.subject_id == subject_id)
        shared = shared.where(Document.subject_id == subject_id)
    author = aliased(User)
    peer_notes = db.execute(
        shared.join(author, author.id == Document.owner_id)
        .add_columns(author.name)
        .order_by(Document.created_at.desc(), Document.id)
        .limit(200),
    )
    return {
        "mine": [
            document_view(note, admin=True)
            for note in db.scalars(
                own.order_by(
                    Document.created_at.desc(),
                    Document.id,
                )
            )
        ],
        "shared": [document_view(note, contributor=name) for note, name in peer_notes],
    }


def inbox_query(student_id: str):
    accessible = for_student(student_id).with_only_columns(Document.id)
    return (
        select(NoteNotification)
        .join(
            Document,
            Document.id == NoteNotification.document_id,
        )
        .where(
            NoteNotification.student_id == student_id,
            Document.shared.is_(True),
            Document.id.in_(accessible),
        )
    )


def notifications_view(db: Session, student_id: str):
    query = inbox_query(student_id)
    unread = db.scalar(
        query.where(NoteNotification.read_at.is_(None)).with_only_columns(func.count())
    )
    author = aliased(User)
    recent = db.execute(
        query.join(author, author.id == Document.owner_id)
        .join(Subject, Subject.id == Document.subject_id)
        .add_columns(Document.title, Subject.id, Subject.name, author.name)
        .order_by(NoteNotification.created_at.desc(), NoteNotification.document_id)
        .limit(100)
    )
    return {
        "unread": unread,
        "items": [
            {
                "id": notification.document_id,
                "title": title,
                "subject_id": key,
                "subject_name": subject,
                "author_name": name,
                "created_at": notification.created_at,
                "read": notification.read_at is not None,
            }
            for notification, title, key, subject, name in recent
        ],
    }


def mark_notification(db: Session, student_id: str, document_id: str):
    entry = db.scalar(inbox_query(student_id).where(NoteNotification.document_id == document_id))
    if entry is None:
        raise HTTPException(404, "This notification is unavailable.")
    if entry.read_at is None:
        entry.read_at = now()
        db.commit()
