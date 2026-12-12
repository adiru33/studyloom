import json
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import sessions
from app.models import Chunk, ProcessingJob, now
from app.services import providers
from app.worker import claim, process_job

ADMIN = {"email": "admin@studyloom.dev", "password": "admin-password-for-tests"}
SOURCE = b"# Newton's Second Law\nNewton's second law states that acceleration equals force divided by mass. The formula is F = m * a."


def auth(client, payload, endpoint="login"):
    response = client.post(f"/api/auth/{endpoint}", json=payload)
    assert response.status_code in (200, 201), response.text
    return response.json()["user"]["id"], {
        "Authorization": f"Bearer {response.json()['access_token']}"
    }


def student(client, name="Ada"):
    return auth(
        client,
        {
            "email": f"{name.lower()}@studyloom.dev",
            "name": name,
            "password": "long-password-is-required",
        },
        "register",
    )


def admin(client):
    return auth(client, ADMIN)[1]


def subject(client, headers, name="Physics"):
    response = client.post(
        "/api/admin/subjects", headers=headers, json={"name": name, "color": "indigo"}
    )
    assert response.status_code == 201
    return response.json()["id"]


def upload(client, headers, subject_id, *, name="Newton.txt", content=SOURCE, **scope):
    return client.post(
        "/api/admin/documents",
        headers=headers,
        data={"subject_id": subject_id, **scope},
        files={"file": (name, content)},
    )


def assign(client, headers, student_id, subject_id, docs=()):
    url = f"/api/admin/students/{student_id}/assignments/{subject_id}"
    result = client.put(
        url, headers=headers, json={"all_materials": not docs, "document_ids": list(docs)}
    )
    assert result.status_code == 204, result.text
    return url


def process(document_id):
    with sessions()() as db:
        job_id = db.scalar(
            select(ProcessingJob.id)
            .where(
                ProcessingJob.document_id == document_id,
            )
            .order_by(ProcessingJob.version.desc())
        )
    assert job_id
    process_job(job_id)
    return job_id


def thread(client, headers, subject_id, **scope):
    response = client.post(
        "/api/conversations", headers=headers, json={"subject_id": subject_id, **scope}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def ask(client, headers, thread_id, question, mode="explain"):
    response = client.post(
        f"/api/conversations/{thread_id}/turns",
        headers=headers,
        json={"question": question, "mode": mode},
    )
    assert response.status_code == 200, response.text
    assert "event: status" in response.text
    assert "event: delta" in response.text, response.text
    result = next(
        line
        for line in response.text.split("event: complete\n")[1].splitlines()
        if line.startswith("data: ")
    )
    return json.loads(result.removeprefix("data: "))


def test_auth_rotation_and_isolation(workspace):
    client = TestClient(workspace)
    _, student_headers = student(client)
    assert client.get("/api/auth/me", headers=student_headers).json()["role"] == "student"
    assert client.get("/api/admin/students", headers=student_headers).status_code == 403
    assert client.post("/api/auth/refresh").status_code == 403
    old = client.cookies.get("studyloom_refresh")
    browser = {"X-Studyloom-Request": "1"}
    refresh = client.post("/api/auth/refresh", headers=browser)
    assert refresh.status_code == 200
    assert client.cookies.get("studyloom_refresh") != old
    expired_client = TestClient(workspace)
    expired_client.cookies.set("studyloom_refresh", old)
    assert expired_client.post("/api/auth/refresh", headers=browser).status_code == 401
    assert client.post("/api/auth/logout", headers=browser).status_code == 204
    assert client.get("/api/auth/me", headers=student_headers).status_code == 401
    bad_login = client.post("/api/auth/login", json={**ADMIN, "password": "wrong"})
    assert bad_login.status_code == 401


def test_document_lifecycle_and_duplicate(workspace):
    client = TestClient(workspace)
    headers = admin(client)
    course = subject(client, headers)
    assert (
        upload(client, headers, course, name="malformed.pdf", content=b"not a pdf").status_code
        == 422
    )
    assert (
        upload(client, headers, course, name="malformed.docx", content=b"not office").status_code
        == 422
    )
    assert upload(client, headers, course, name="unsupported.html").status_code == 415
    assert upload(client, headers, course, content=b"").status_code == 422
    uploaded = upload(client, headers, course)
    assert uploaded.status_code == 201, uploaded.text
    document = uploaded.json()["id"]
    assert upload(client, headers, course, name="duplicate.txt").status_code == 409
    process(document)
    documents = client.get("/api/admin/documents", headers=headers).json()
    assert documents[0]["status"] == "ready"
    assert documents[0]["details"]["chunks"] == 1
    path = f"/api/admin/documents/{document}"
    replacement = client.put(
        f"{path}/content",
        headers=headers,
        files={"file": ("replaced.txt", b"Momentum is mass times velocity.")},
    )
    assert replacement.json()["version"] == 2
    assert replacement.json()["status"] == "queued"
    with sessions()() as db:
        assert db.scalar(select(func.count()).select_from(Chunk)) == 0
    process(document)
    original = client.get(f"/api/materials/{document}/download", headers=headers)
    assert original.content == b"Momentum is mass times velocity."
    assert client.delete(path, headers=headers).status_code == 204
    with sessions()() as db:
        assert db.scalar(select(func.count()).select_from(Chunk)) == 0
        assert db.scalar(select(func.count()).select_from(ProcessingJob)) == 0


def test_retrieval_chat_citations_quiz_and_revocation(workspace):
    client = TestClient(workspace)
    teacher = admin(client)
    student_id, ada = student(client)
    _, bob = student(client, "Bob")
    physics = subject(client, teacher)
    chemistry = subject(client, teacher, "Chemistry")
    chapter = client.post(
        f"/api/admin/subjects/{physics}/chapters", headers=teacher, json={"name": "Motion"}
    ).json()["id"]
    topic = client.post(
        f"/api/admin/chapters/{chapter}/topics", headers=teacher, json={"name": "Forces"}
    ).json()["id"]
    doc = upload(client, teacher, physics, chapter_id=chapter, topic_id=topic).json()["id"]
    private = upload(
        client,
        teacher,
        physics,
        name="Private notes.txt",
        content=b"Quantum acceleration details are restricted to other students.",
    ).json()["id"]
    elsewhere = upload(client, teacher, chemistry, content=SOURCE).json()["id"]
    for item in (doc, private, elsewhere):
        process(item)
    course = assign(client, teacher, student_id, physics, [doc])
    assert [row["id"] for row in client.get("/api/materials", headers=ada).json()] == [doc]
    assert client.get(f"/api/materials/{private}/download", headers=ada).status_code == 404
    assert (
        client.post("/api/conversations", headers=ada, json={"subject_id": chemistry}).status_code
        == 404
    )
    scoped = thread(client, ada, physics, chapter_id=chapter, topic_id=topic)
    detail = f"/api/conversations/{scoped}"
    assert client.get(detail, headers=bob).status_code == 404
    assert client.delete(detail, headers=bob).status_code == 404
    answer = ask(client, ada, scoped, "What does Newton's second law say about force?")["message"]
    assert not answer["insufficient"]
    assert answer["citations"][0]["document_id"] == doc
    assert answer["citations"][0]["section"] == "Newton's Second Law"
    cite = answer["citations"][0]
    path = f"/api/materials/{doc}/source/{cite['chunk_id']}"
    assert "acceleration" in client.get(path, headers=ada).json()["excerpt"]
    assert client.get(path, headers=bob).status_code == 404
    note = {"message_id": answer["id"]}
    assert client.put("/api/notes", headers=bob, json=note).status_code == 404
    assert client.put("/api/notes", headers=ada, json=note).status_code == 204
    assert len(client.get("/api/notes", headers=ada).json()) == 1
    assert client.get("/api/notes", headers=bob).json() == []
    quiz = ask(client, ada, scoped, "Quiz me on Newton's second law and force", "quiz")["message"]
    assert quiz["quiz"][0]["answer"] is None
    payload = {
        "message_id": quiz["id"],
        "index": 0,
        "answer": "Acceleration is force divided by mass",
    }
    assert client.post("/api/quiz/check", headers=bob, json=payload).status_code == 404
    assert client.post("/api/quiz/check", headers=ada, json=payload).status_code == 200
    assert client.delete(course, headers=teacher).status_code == 204
    history = client.get(detail, headers=ada).json()["messages"]
    assert history[1]["unavailable"] and history[1]["citations"] == []
    assert client.get(path, headers=ada).status_code == 404
    assert client.get("/api/notes", headers=ada).json()[0]["unavailable"]


def test_abstains_without_matching_material_and_regenerates(workspace):
    client = TestClient(workspace)
    teacher = admin(client)
    sid, learner = student(client)
    course = subject(client, teacher)
    doc = upload(client, teacher, course).json()["id"]
    process(doc)
    assign(client, teacher, sid, course)
    chat = thread(client, learner, course)
    result = ask(client, learner, chat, "Baroque architecture Handel violin concerto")
    assert result["message"]["insufficient"]
    assert result["message"]["citations"] == []
    response = client.post(f"/api/conversations/{chat}/regenerate", headers=learner)
    assert "event: complete" in response.text
    history = client.get(f"/api/conversations/{chat}", headers=learner).json()["messages"]
    assert len(history) == 2 and history[1]["id"] != result["message"]["id"]


def test_worker_retries_permanent_failures_and_fencing(workspace, monkeypatch):
    client = TestClient(workspace)
    headers = admin(client)
    course = subject(client, headers)
    broken = upload(
        client, headers, course, name="broken.pdf", content=b"%PDF-1.4\ntruncated"
    ).json()
    process(broken["id"])
    good = upload(client, headers, course).json()

    class Unavailable:
        def embed(self, *args, **kwargs):
            raise providers.ProviderUnavailable("Unavailable during test")

    monkeypatch.setattr("app.worker.embeddings", Unavailable)
    job_id = process(good["id"])
    path = f"/api/admin/documents/{good['id']}/jobs"
    assert client.get(path, headers=headers).json()[0]["status"] == "queued"
    for _ in range(2):
        with sessions()() as db:
            db.get(ProcessingJob, job_id).available_at = now() - timedelta(seconds=1)
            db.commit()
        process_job(job_id)
    assert client.get(path, headers=headers).json()[0]["status"] == "failed"
    items = {
        item["id"]: item for item in client.get("/api/admin/documents", headers=headers).json()
    }
    assert items[broken["id"]]["status"] == "failed"
    assert items[good["id"]]["error"] == "Unavailable during test"
    assert claim(job_id) is None


def test_student_deactivation_revokes_active_session(workspace):
    client = TestClient(workspace)
    teacher = admin(client)
    sid, learner = student(client)
    result = client.patch(f"/api/admin/students/{sid}", headers=teacher, json={"active": False})
    assert result.status_code == 200
    assert client.get("/api/auth/me", headers=learner).status_code == 401
