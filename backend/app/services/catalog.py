from fastapi import HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Assignment, Document, LoginSession, MaterialAssignment, User
from app.repositories import require_record
from app.schemas import AssignmentInput


def save_changes(db: Session, error: str):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, error) from None


def student_record(db: Session, student_id: str, lock: bool = False) -> User:
    user = db.get(User, student_id, with_for_update=lock)
    if user is None or user.role != "student":
        raise HTTPException(404, "This student is unavailable.")
    return user


def change_assignment(db: Session, student_id: str, subject_id: str, data: AssignmentInput | None):
    from app.models import Subject

    student_record(db, student_id, lock=True)
    require_record(db, Subject, subject_id)
    assignment = db.get(Assignment, (student_id, subject_id))
    docs = set(data.document_ids) if data else set()
    subject_docs = select(Document.id).where(
        Document.subject_id == subject_id, Document.owner_id.is_(None)
    )
    if data and (data.all_materials and docs):
        raise HTTPException(422, "Select all materials or choose individual files.")
    if docs and set(db.scalars(subject_docs.where(Document.id.in_(docs)))) != docs:
        raise HTTPException(422, "Choose files from this subject.")
    db.execute(
        delete(MaterialAssignment).where(
            MaterialAssignment.student_id == student_id,
            MaterialAssignment.document_id.in_(subject_docs),
        )
    )
    if not data:
        if assignment:
            db.delete(assignment)
    else:
        if assignment is None:
            assignment = Assignment(student_id=student_id, subject_id=subject_id)
            db.add(assignment)
        assignment.all_materials = data.all_materials
        db.add_all([MaterialAssignment(student_id=student_id, document_id=doc) for doc in docs])
    save_changes(db, "The assignment changed. Reload the student and try again.")


def set_student_active(db: Session, student_id: str, active: bool):
    student = student_record(db, student_id, lock=True)
    student.active = active
    if not active:
        db.execute(
            update(LoginSession).where(LoginSession.user_id == student_id).values(revoked=True)
        )
    db.commit()
    return student
