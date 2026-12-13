from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field, StringConstraints

ID = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1500)]
Mode = Literal["source", "explain", "detailed", "solve", "notes", "practice", "quiz"]
Color = Literal["indigo", "mint", "peach", "sky", "rose"]


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class Registration(Credentials):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    password: str = Field(min_length=12, max_length=128)


class SubjectInput(BaseModel):
    name: Name
    description: str = Field(default="", max_length=600)
    color: Color = "indigo"


class NameInput(BaseModel):
    name: Name


class Scope(BaseModel):
    subject_id: ID
    chapter_id: ID | None = None
    topic_id: ID | None = None


class DocumentEdit(Scope):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)]


class NoteVisibility(BaseModel):
    shared: bool


class AssignmentInput(BaseModel):
    all_materials: bool = True
    document_ids: list[ID] = Field(default_factory=list, max_length=1000)


class ActiveInput(BaseModel):
    active: bool


class TurnInput(BaseModel):
    question: Question
    mode: Mode = "explain"


class QuizAttempt(BaseModel):
    message_id: ID
    index: int = Field(ge=0, le=9)
    answer: Question


class SaveInput(BaseModel):
    message_id: ID
