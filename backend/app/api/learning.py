import json
import logging
from collections.abc import Iterator

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.config import settings
from app.models import Chunk, Citation, Document
from app.schemas import ID, QuizAttempt, SaveInput, Scope, TurnInput
from app.security import Db, Student, limit
from app.services.learning import (
    answer_turn,
    conversations,
    new_conversation,
    owned_conversation,
    owned_message,
    prepare,
    remove_note,
    save_note,
    save_turn,
    saved_notes,
    thread_messages,
    versions_for,
)
from app.services.providers import ProviderUnavailable
from app.services.rag import Hit, generate

log = logging.getLogger(__name__)
router = APIRouter(tags=["learning"])


@router.get("/conversations")
def history(db: Db, student: Student):
    return conversations(db, student.id)


@router.post("/conversations", status_code=201)
def create(scope: Scope, db: Db, student: Student):
    return new_conversation(db, student.id, scope)


@router.get("/conversations/{thread_id}")
def messages(thread_id: ID, db: Db, student: Student):
    return thread_messages(db, thread_id, student.id)


@router.delete("/conversations/{thread_id}", status_code=204)
def remove(thread_id: ID, db: Db, student: Student):
    db.delete(owned_conversation(db, thread_id, student.id, lock=True))
    db.commit()


def event(kind: str, data: dict) -> str:
    return f"event: {kind}\ndata: {json.dumps(data, default=str, ensure_ascii=False)}\n\n"


def stream(db: Db, student: Student, thread_id: ID, data: TurnInput | None):
    turn = prepare(db, student.id, thread_id, data)
    rate = settings().chat_requests_per_minute
    if turn.mode == "source":
        limit("source_lookup", student.id, min(120, max(30, 3 * rate)))
    else:
        limit("chat", student.id, rate)
    db.rollback()

    def events() -> Iterator[str]:
        yield event("status", {"message": "Searching your assigned materials…"})
        try:
            answer = answer_turn(turn)
            result = save_turn(turn, answer)
            for block in answer.text.split("\n\n"):
                yield event("delta", {"text": block + "\n\n"})
            yield event("complete", result)
        except (HTTPException, ProviderUnavailable) as exc:
            message = exc.detail if isinstance(exc, HTTPException) else str(exc)
            yield event("error", {"message": message})
        except Exception as exc:
            log.error("learning_turn_failed", extra={"error_type": type(exc).__name__})
            yield event("error", {"message": "The answer could not be saved. Please retry."})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.post("/conversations/{thread_id}/turns")
def ask(thread_id: ID, payload: TurnInput, db: Db, student: Student):
    return stream(db, student, thread_id, payload)


@router.post("/conversations/{thread_id}/regenerate")
def regenerate(thread_id: ID, db: Db, student: Student):
    return stream(db, student, thread_id, None)


@router.post("/quiz/check")
def check(data: QuizAttempt, db: Db, student: Student):
    student_id = student.id
    limit("chat", student_id, settings().chat_requests_per_minute)
    message = owned_message(db, student_id, data.message_id)
    if message.mode != "quiz" or data.index >= len(message.quiz):
        raise HTTPException(404, "This quiz question is unavailable.")
    item, evidence = message.quiz[data.index], message.evidence
    row = db.execute(
        select(
            Chunk.id,
            Document.id,
            Document.version,
            Document.title,
            Chunk.page,
            Chunk.section,
            Chunk.text,
        )
        .join(Citation, Citation.chunk_id == Chunk.id)
        .join(Document, Document.id == Chunk.document_id)
        .where(Citation.message_id == message.id, Citation.position == item["citation"])
    ).first()
    if row is None:
        raise HTTPException(404, "This source passage is unavailable.")
    db.rollback()
    try:
        question = f"Quiz question: {item['question']}\nStudent answer: {data.answer}"
        result = generate(question, "grade", [Hit(*row)], expected=item["answer"])
    except ProviderUnavailable as exc:
        raise HTTPException(503, str(exc)) from None
    if versions_for(db, student_id, evidence) != evidence:
        raise HTTPException(409, "The quiz source has changed. Start a new quiz.")
    return {"feedback": result.text, "insufficient": result.insufficient}


@router.get("/notes")
def notes(db: Db, student: Student):
    return saved_notes(db, student.id)


@router.put("/notes", status_code=204)
def pin(payload: SaveInput, db: Db, student: Student):
    save_note(db, student.id, payload.message_id)


@router.delete("/notes/{message_id}", status_code=204)
def unpin(message_id: ID, db: Db, student: Student):
    remove_note(db, student.id, message_id)
