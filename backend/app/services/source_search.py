import math
import re
from collections.abc import Iterable

from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import Session

from app.models import Chunk, Document
from app.schemas import Scope
from app.services.rag import Answer, Hit, insufficient, normalized, readable, scope_query

STOP_WORDS = frozenset(
    """
a an about after all also am and any are as at be because been before being between both but by
can could did do does doing down during each few for from further give had has have having here
how i if in into is it its just like make many may me more most much my need no nor not now of
off on once only or other our out over please same say should show so some state such tell than
that the their them then there these they this those through to too under until up use very was
way we were what when where which while who why will with would you your explain describe list
define according document material materials note notes concept example examples works know used
""".split()
)
WORDS = re.compile(r"[^\W_]+", re.UNICODE)
SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+")
FOLLOW_UP = re.compile(r"^(and\b|what about\b|how about\b|why (is|does) (it|that)\b)", re.I)
MARKDOWN_PUNCTUATION = re.compile(r"([\\`*_{}\[\]()#$<>|~])")
SEARCH_LIMIT = 64


def keywords(text: str) -> list[str]:
    return list(
        dict.fromkeys(
            term
            for term in WORDS.findall(text.casefold())
            if (len(term) >= 2 or term.isdecimal()) and term not in STOP_WORDS
        )
    )[:24]


def root(term: str) -> str:
    # PostgreSQL does English stemming during candidate retrieval. This small
    # normalization also keeps passage reranking and the SQLite path consistent.
    if len(term) > 4 and term.endswith("ies"):
        return term[:-3] + "y"
    if len(term) > 4 and term.endswith(("ches", "shes", "sses", "xes", "oes")):
        return term[:-2]
    if len(term) > 3 and term.endswith("s") and not term.endswith(("ss", "us", "is")):
        return term[:-1]
    return term


def roots(terms: Iterable[str]) -> set[str]:
    return {root(term) for term in terms}


def candidates(db: Session, student_id: str, scope: Scope, words: list[str]):
    query = (
        select(
            Chunk.id,
            Document.id,
            Document.version,
            Document.title,
            Chunk.page,
            Chunk.section,
            Chunk.text,
        )
        .join(Document, Document.id == Chunk.document_id)
        .where(Document.id.in_(scope_query(student_id, scope).with_only_columns(Document.id)))
    )
    if db.bind.dialect.name == "postgresql":
        english = literal_column("'english'")
        index = func.to_tsvector(english, Chunk.text)
        terms = func.to_tsquery(english, " | ".join(words))
        query = (
            query.where(index.bool_op("@@")(terms))
            .order_by(
                func.ts_rank_cd(index, terms).desc(),
                Chunk.id,
            )
            .limit(SEARCH_LIMIT)
        )
    return (Hit(*row) for row in db.execute(query))


def passages(text: str):
    for paragraph in re.split(r"\n\s*\n", text):
        clean = normalized(paragraph)
        if not clean:
            continue
        sentences = SENTENCE_BREAK.split(clean)
        for index, sentence in enumerate(sentences):
            if len(sentence) > 480:
                yield sentence[:480].rsplit(" ", 1)[0] or sentence[:480]
                continue
            passage = sentence
            for following in sentences[index + 1 : index + 3]:
                if len(passage) + len(following) >= 480:
                    break
                passage += " " + following
            yield passage


def source_answer(db: Session, student_id: str, scope: Scope, question: str, prior: str) -> Answer:
    query = f"{prior}\n{question}" if prior and FOLLOW_UP.match(question) else question
    words = keywords(query)
    terms = roots(words)
    if not terms:
        return insufficient()
    coverage = min(4, max(2, math.ceil(len(terms) * 0.45))) if len(terms) > 1 else 1
    requested_numbers = {term for term in terms if term.isdecimal()}
    ranked = []
    for hit in candidates(db, student_id, scope, words):
        heading = terms & roots(keywords(f"{hit.title} {hit.section or ''}"))
        matched = terms & roots(WORDS.findall(hit.text.casefold()))
        if len(heading | matched) < coverage or not matched:
            continue
        for quote in passages(hit.text):
            if len(quote) < 12:
                continue
            found = matched & roots(WORDS.findall(quote.casefold()))
            if found:
                score = (
                    6 * len(found)
                    + 3 * len(heading)
                    + len(matched)
                    + 12 * len(found & requested_numbers)
                    - len(quote) / 1800
                )
                ranked.append((score, hit, quote, found))
    if not ranked:
        return insufficient()

    ranked.sort(key=lambda result: (-result[0], result[1].title.casefold(), result[1].id))
    citations: list[tuple[Hit, str]] = []
    covered: set[str] = set()
    for score, hit, quote, found in ranked:
        if score < 0.48 * ranked[0][0]:
            continue
        if citations and (
            not (found - covered) or any(quote in previous for _, previous in citations)
        ):
            continue
        citations.append((hit, quote))
        covered.update(found)
        if len(citations) == 3:
            break

    excerpts = [
        f"> {MARKDOWN_PUNCTUATION.sub(r'\\\1', readable(quote))} 〔{index}〕"
        for index, (_, quote) in enumerate(citations, 1)
    ]
    return Answer(
        "**From your study materials**\n\n" + "\n\n".join(excerpts),
        citations,
        [],
        [],
        {hit.document_id: hit.version for hit, _ in citations},
    )
