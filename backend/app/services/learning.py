from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import sessions
from app.models import Citation, Conversation, Document, Message, SavedNote, User, now
from app.repositories import assigned_subject, for_student, shape, validate_scope
from app.schemas import Scope, TurnInput
from app.services.rag import Answer, generate, retrieve, scope_query
from app.services.source_search import source_answer


def conversation_view(thread: Conversation):
    return shape(thread, "id", "title", "subject_id", "chapter_id", "topic_id", "updated_at")


def owned_conversation(db: Session, thread_id: str, student_id: str, lock: bool = False):
    query = select(Conversation).where(
        Conversation.id == thread_id, Conversation.student_id == student_id
    )
    thread = db.scalar(query.with_for_update() if lock else query)
    if thread is None:
        raise HTTPException(404, "This conversation is unavailable.")
    return thread


def conversations(db: Session, student_id: str):
    query = (
        select(Conversation)
        .where(
            Conversation.student_id == student_id,
        )
        .order_by(Conversation.updated_at.desc(), Conversation.id)
        .limit(100)
    )
    return [conversation_view(thread) for thread in db.scalars(query)]


def new_conversation(db: Session, student_id: str, scope: Scope):
    assigned_subject(db, student_id, scope.subject_id)
    validate_scope(db, scope)
    thread = Conversation(student_id=student_id, **scope.model_dump())
    db.add(thread)
    db.commit()
    return conversation_view(thread)


def citation_view(citation: Citation):
    return shape(
        citation,
        "position",
        "chunk_id",
        "document_id",
        "document_title",
        "page",
        "section",
        "quote",
    )


def versions_for(db: Session, student_id: str, document_ids):
    return dict(
        db.execute(
            for_student(student_id)
            .where(
                Document.id.in_(document_ids),
            )
            .with_only_columns(Document.id, Document.version)
        ).all()
    )


def can_view(message: Message, versions: dict) -> bool:
    return all(versions.get(key) == version for key, version in message.evidence.items())


def message_view(message: Message, versions: dict, citations: list[dict], saved: bool):
    result = shape(
        message, "id", "role", "content", "mode", "created_at", "followups", "insufficient"
    )
    if not can_view(message, versions):
        return {
            **result,
            "content": "The source materials for this answer are no longer available.",
            "followups": [],
            "citations": [],
            "quiz": [],
            "saved": saved,
            "unavailable": True,
        }
    quiz = [{**item, "answer": None} if message.mode == "quiz" else item for item in message.quiz]
    return {**result, "citations": citations, "quiz": quiz, "saved": saved, "unavailable": False}


def view_messages(db: Session, student_id: str, messages: list[Message]):
    versions = versions_for(
        db, student_id, {key for message in messages for key in message.evidence}
    )
    ids = [message.id for message in messages]
    grouped: dict[str, list] = {}
    for cite in db.scalars(
        select(Citation).where(Citation.message_id.in_(ids)).order_by(Citation.position)
    ):
        grouped.setdefault(cite.message_id, []).append(citation_view(cite))
    saved = set(
        db.scalars(
            select(SavedNote.message_id).where(
                SavedNote.student_id == student_id,
                SavedNote.message_id.in_(ids),
            )
        )
    )
    return [
        message_view(message, versions, grouped.get(message.id, []), message.id in saved)
        for message in messages
    ]


def thread_messages(db: Session, thread_id: str, student_id: str):
    thread = owned_conversation(db, thread_id, student_id)
    result = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == thread.id)
            .order_by(
                Message.created_at.desc(),
                Message.id.desc(),
            )
            .limit(200)
        )
    )
    return {
        "conversation": conversation_view(thread),
        "messages": view_messages(db, student_id, result[::-1]),
    }


@dataclass(frozen=True)
class Turn:
    student_id: str
    thread_id: str
    scope: Scope
    revision: int
    question: str
    mode: str
    prior: str
    regenerate_id: str | None


def prepare(db: Session, student_id: str, thread_id: str, data: TurnInput | None):
    thread = owned_conversation(db, thread_id, student_id)
    assigned_subject(db, student_id, thread.subject_id)
    previous = list(
        db.scalars(
            select(Message)
            .where(
                Message.conversation_id == thread.id,
                Message.role == "user",
            )
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(2)
        )
    )
    scope = Scope.model_validate(thread, from_attributes=True)
    if data:
        return Turn(
            student_id,
            thread_id,
            scope,
            thread.revision,
            data.question,
            data.mode,
            previous[0].content if previous else "",
            None,
        )
    if not previous:
        raise HTTPException(409, "Ask a question before regenerating an answer.")
    last = previous[0]
    return Turn(
        student_id,
        thread_id,
        scope,
        thread.revision,
        last.content,
        last.mode,
        previous[1].content if len(previous) > 1 else "",
        last.id,
    )


def answer_turn(turn: Turn):
    query = turn.question
    with sessions()() as db:
        if turn.mode == "source":
            return source_answer(db, turn.student_id, turn.scope, query, turn.prior)
        hits = retrieve(db, turn.student_id, turn.scope, query)
        if turn.prior and (not hits or len(query.split()) <= 7):
            contextual = retrieve(db, turn.student_id, turn.scope, f"{turn.prior}\n{query}")
            if contextual:
                hits = contextual
    return generate(turn.question, turn.mode, hits, prior=turn.prior)


def save_turn(turn: Turn, answer: Answer):
    with sessions()() as db:
        thread = owned_conversation(db, turn.thread_id, turn.student_id, lock=True)
        student = db.get(User, turn.student_id, with_for_update=True)
        if not student or not student.active:
            raise HTTPException(403, "Student access is unavailable.")
        assigned_subject(db, turn.student_id, thread.subject_id)
        if thread.revision != turn.revision:
            raise HTTPException(409, "This conversation changed. Reload it and try again.")
        if answer.evidence:
            current = dict(
                db.execute(
                    scope_query(turn.student_id, turn.scope)
                    .where(
                        Document.id.in_(answer.evidence),
                    )
                    .with_only_columns(Document.id, Document.version)
                    .with_for_update(of=Document)
                ).all()
            )
            if current != answer.evidence:
                raise HTTPException(409, "The source materials changed. Try the question again.")
        user_message = None
        if turn.regenerate_id:
            db.execute(
                delete(Message).where(
                    Message.parent_id == turn.regenerate_id,
                    Message.conversation_id == thread.id,
                )
            )
        else:
            user_message = Message(
                conversation_id=thread.id, role="user", content=turn.question, mode=turn.mode
            )
            db.add(user_message)
            db.flush()
        assistant = Message(
            conversation_id=thread.id,
            role="assistant",
            content=answer.text,
            mode=turn.mode,
            insufficient=answer.insufficient,
            quiz=answer.quiz,
            followups=answer.followups,
            evidence=answer.evidence,
            parent_id=turn.regenerate_id or user_message.id,
        )
        db.add(assistant)
        db.flush()
        cites = []
        for index, (hit, quote) in enumerate(answer.citations, 1):
            cite = Citation(
                message_id=assistant.id,
                position=index,
                chunk_id=hit.id,
                document_id=hit.document_id,
                document_title=hit.title,
                page=hit.page,
                section=hit.section,
                quote=quote,
            )
            cites.append(cite)
        db.add_all(cites)
        if thread.revision == 0:
            thread.title = turn.question[:78].rstrip()
        thread.revision += 1
        thread.updated_at = now()
        db.commit()
        return {
            "conversation": conversation_view(thread),
            "message": message_view(
                assistant, answer.evidence, [citation_view(c) for c in cites], False
            ),
            "question": message_view(user_message, {}, [], False) if user_message else None,
        }


def owned_message(db: Session, student_id: str, message_id: str):
    message = db.scalar(
        select(Message)
        .join(Conversation)
        .where(
            Message.id == message_id,
            Message.role == "assistant",
            Conversation.student_id == student_id,
        )
    )
    if message is None:
        raise HTTPException(404, "This answer is unavailable.")
    if not can_view(message, versions_for(db, student_id, message.evidence)):
        raise HTTPException(404, "The source materials are no longer available.")
    return message


def save_note(db: Session, student_id: str, message_id: str):
    message = owned_message(db, student_id, message_id)
    if message.insufficient:
        raise HTTPException(422, "Only answers grounded in your materials can be saved.")
    note = SavedNote(student_id=student_id, message_id=message.id)
    db.add(note)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()


def remove_note(db: Session, student_id: str, message_id: str):
    db.execute(
        delete(SavedNote).where(
            SavedNote.student_id == student_id, SavedNote.message_id == message_id
        )
    )
    db.commit()


def saved_notes(db: Session, student_id: str):
    result = list(
        db.execute(
            select(Message, Conversation.title, SavedNote.created_at)
            .join(SavedNote, SavedNote.message_id == Message.id)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(Conversation.student_id == student_id, SavedNote.student_id == student_id)
            .order_by(SavedNote.created_at.desc())
            .limit(200)
        )
    )
    views = view_messages(db, student_id, [row[0] for row in result])
    return [
        {**view, "title": row[1], "saved_at": row[2], "conversation_id": row[0].conversation_id}
        for view, row in zip(views, result, strict=True)
    ]
