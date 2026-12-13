from datetime import UTC, datetime
from uuid import uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.config import EMBEDDING_DIM
from app.db import Base


def uid() -> str:
    return uuid4().hex


def now() -> datetime:
    return datetime.now(UTC)


class Record:
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class User(Record, Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role in ('admin','student')", name="ck_user_role"),)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(512))
    role: Mapped[str] = mapped_column(String(12), default="student")
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class LoginSession(Record, Base):
    __tablename__ = "login_sessions"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    refresh_digest: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class Subject(Record, Base):
    __tablename__ = "subjects"
    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str] = mapped_column(String(600), default="")
    color: Mapped[str] = mapped_column(String(20), default="indigo")


class Chapter(Record, Base):
    __tablename__ = "chapters"
    __table_args__ = (UniqueConstraint("subject_id", "name", name="uq_chapter_subject_name"),)
    subject_id: Mapped[str] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(120))


class Topic(Record, Base):
    __tablename__ = "topics"
    __table_args__ = (UniqueConstraint("chapter_id", "name", name="uq_topic_chapter_name"),)
    chapter_id: Mapped[str] = mapped_column(ForeignKey("chapters.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(120))


class Document(Record, Base):
    __tablename__ = "documents"
    __table_args__ = (
        Index(
            "uq_curriculum_documents_checksum",
            "subject_id",
            "checksum",
            unique=True,
            postgresql_where=text("owner_id IS NULL"),
            sqlite_where=text("owner_id IS NULL"),
        ),
        Index("uq_student_documents_checksum", "subject_id", "owner_id", "checksum", unique=True),
        Index("ix_documents_owner_created", "owner_id", "created_at"),
        CheckConstraint("owner_id IS NOT NULL OR NOT shared", name="ck_shared_student_note"),
        Index("ix_documents_scope", "subject_id", "chapter_id", "topic_id", "status"),
        CheckConstraint("status in ('queued','processing','ready','failed')", name="ck_doc_state"),
    )
    subject_id: Mapped[str] = mapped_column(ForeignKey("subjects.id", ondelete="RESTRICT"))
    chapter_id: Mapped[str | None] = mapped_column(ForeignKey("chapters.id", ondelete="RESTRICT"))
    topic_id: Mapped[str | None] = mapped_column(ForeignKey("topics.id", ondelete="RESTRICT"))
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    shared: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    title: Mapped[str] = mapped_column(String(180))
    filename: Mapped[str] = mapped_column(String(250))
    file_type: Mapped[str] = mapped_column(String(4))
    checksum: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(32), unique=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(12), default="queued")
    error: Mapped[str | None] = mapped_column(String(400))
    details: Mapped[dict] = mapped_column(JSON, default=dict)


class Assignment(Base):
    __tablename__ = "subject_assignments"
    student_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    subject_id: Mapped[str] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    all_materials: Mapped[bool] = mapped_column(Boolean, default=True)


class MaterialAssignment(Base):
    __tablename__ = "material_assignments"
    student_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class ProcessingJob(Record, Base):
    __tablename__ = "processing_jobs"
    __table_args__ = (
        UniqueConstraint("document_id", "version", name="uq_job_document_version"),
        Index("ix_jobs_dispatch", "status", "available_at", "dispatch_after"),
        CheckConstraint(
            "status in ('queued','processing','ready','failed','cancelled')", name="ck_job_state"
        ),
    )
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12), default="queued")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    dispatch_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    lease: Mapped[str | None] = mapped_column(String(32))
    error: Mapped[str | None] = mapped_column(String(400))


class Chunk(Record, Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "ordinal", name="uq_chunk_document_ordinal"),
        Index(
            "ix_chunks_full_text", text("to_tsvector('english', text)"), postgresql_using="gin"
        ).ddl_if(dialect="postgresql"),
    )
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    ordinal: Mapped[int] = mapped_column(Integer)
    page: Mapped[int | None] = mapped_column(Integer)
    section: Mapped[str | None] = mapped_column(String(200))
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
    embedding_revision: Mapped[str] = mapped_column(String(160))


class NoteNotification(Base):
    __tablename__ = "note_notifications"
    __table_args__ = (Index("ix_note_notifications_inbox", "student_id", "created_at"),)
    student_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Conversation(Record, Base):
    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversations_owner_updated", "student_id", "updated_at"),)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    subject_id: Mapped[str] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"))
    chapter_id: Mapped[str | None] = mapped_column(ForeignKey("chapters.id", ondelete="SET NULL"))
    topic_id: Mapped[str | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(120), default="New conversation")
    revision: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Message(Record, Base):
    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_messages_thread_created", "conversation_id", "created_at", "id"),
        CheckConstraint("role in ('user','assistant')", name="ck_message_role"),
    )
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(12))
    content: Mapped[str] = mapped_column(Text)
    mode: Mapped[str] = mapped_column(String(20))
    insufficient: Mapped[bool] = mapped_column(Boolean, default=False)
    followups: Mapped[list] = mapped_column(JSON, default=list)
    quiz: Mapped[list] = mapped_column(JSON, default=list)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"))


class Citation(Base):
    __tablename__ = "citations"
    message_id: Mapped[str] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    chunk_id: Mapped[str | None] = mapped_column(
        ForeignKey("document_chunks.id", ondelete="SET NULL")
    )
    document_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))
    document_title: Mapped[str] = mapped_column(String(180))
    page: Mapped[int | None] = mapped_column(Integer)
    section: Mapped[str | None] = mapped_column(String(200))
    quote: Mapped[str] = mapped_column(Text)


class SavedNote(Record, Base):
    __tablename__ = "saved_notes"
    __table_args__ = (
        UniqueConstraint("student_id", "message_id", name="uq_saved_student_message"),
    )
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    message_id: Mapped[str] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), index=True
    )
