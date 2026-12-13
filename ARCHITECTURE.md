# Studyloom architecture

## Application and data

Caddy serves the React and TypeScript application and proxies API requests to FastAPI. SQLAlchemy maps PostgreSQL records for accounts, login sessions, curriculum, assignments, documents, jobs, chunks, conversations, messages, citations, and saved notes. Alembic provisions the schema and pgvector extension. The two roles are constrained in the user table and checked at the API boundary. Administrator bootstrap uses an explicit CLI command.

A student first needs a subject assignment. That assignment can grant either all teacher materials or an explicit set of teacher document IDs. Student uploads additionally require ownership or an active share within the subject. Shared notes are visible to current classmates while the author remains active and assigned to the subject. Admins can moderate shared notes. Private uploads are omitted from administrator document reads. A ready share creates a notification for each currently assigned active classmate in the same transaction as publication. Visibility is rechecked when the recipient opens the inbox, file, citation, or tutor answer. The same join controls the library, downloads, passage previews, and vector retrieval. All conversation and note requests are scoped to the signed-in owner. Each generated answer records the document versions the model received. When a document is removed, access is revoked, or a stored revision changes, the API withholds its previous answer and citation payload. A downloaded copy is outside that control.

Passwords use Argon2. Access JWTs are short-lived and tied to server-side sessions. A hashed, rotated refresh credential lives in an HttpOnly same-site cookie. Logout and deactivation revoke existing sessions. The browser keeps the access token in memory. Redis provides login and tutor request limits. The app produces JSON request logs without questions, file contents, or credential values.

## Ingestion and recovery

1. FastAPI checks file size, extension, file structure or encoding, and SHA-256. The private originals directory uses opaque storage keys. A database constraint prevents duplicate bytes in the same subject.
2. The API persists the document and processing job in one transaction. Celery Beat dispatches eligible jobs through Redis at five-second intervals. A broker interruption can delay dispatch while the job remains in PostgreSQL.
3. The worker takes a time-limited database lease. It extracts units with PDF page, PowerPoint slide, or text/Word section references when present. The PDF extractor accepts an optional OCR callable for untexted pages. The shipped system requires an OCR-processed upload for image-only PDFs.
4. LangChain splits each unit while retaining its source location. Embeddings are generated in batches, validated, and stored beside the corresponding text and embedding-model revision.
5. The worker checks the document revision and lease before publishing results. A single transaction inserts chunks and marks the revision ready. Transient failures are retried with backoff. Invalid documents receive a terminal failure. Reprocess creates a fresh job.
6. Replacement uses a new immutable storage key and cancels any older in-flight job. Deletion cascades jobs and vectors and clears original storage. Database and filesystem writes cannot share a transaction. Restore database and file backups together, and periodically reconcile storage keys after an unclean shutdown.

Production containers place FastAPI and the worker on the same persistent private originals volume. Redis and the worker can be restarted without discarding queued PostgreSQL jobs. Keep one scheduler and add worker capacity when ingestion throughput requires it. Large PDF parsing should remain in isolated, resource-bounded workers.

## Tutor and evidence

A conversation fixes the requested subject, chapter, and topic. Quick answer uses a PostgreSQL full-text index to select candidates from authorized chunks, reranks contiguous passages using the question terms and numbers, and displays exact excerpts. It completes without sentence generation and can run while the inference model is busy. The backend uses that scope and the student's current document grants before it ranks pgvector cosine distance. Exact scoped ranking keeps results deterministic for bounded course collections. The model revision prevents comparing embeddings created by different models. Larger deployments can benchmark an approximate index with authorization-aware filtering before introducing it.

The LangChain prompt separates trusted instructions from document and student data, supplies a strict response shape, and gives the model no tools. Each block and quiz item must point to a real retrieved passage and provide a matching verbatim excerpt. Citation metadata originates in the database. Invalid, missing, or below-threshold evidence produces a visible insufficient-context answer. The student can read the cited page or section and download its original. Citation validation establishes the existence and location of the excerpt. It cannot prove that every generated interpretation is correct.

Follow-ups may use the previous student question for disambiguation. Previous generated answers are excluded from the evidence. Quiz answers remain server-side until grading. The server rechecks permissions and source versions before it commits a turn. Optimistic conversation revisions handle overlapping questions. The HTTP response streams progress and then validated blocks over SSE. Unverified model tokens are buffered so they cannot be shown before evidence checks.

The pipeline has a fixed retrieval and validation sequence. Its LangChain splitter and prompt composition cover the orchestration without an agent loop. The same embedding and chat interfaces support local, hosted, and test adapters. Provider responses are bounded by timeout and limited retries. An unconfigured or unavailable provider returns a recoverable error.

## Operations

Enable TLS and protect the public hostname. Monitor disk space, model availability, job failure rate, and latency. Scale the API and worker independently with a shared originals store. PostgreSQL row locks protect document lifecycle transitions and version fencing. Back up the database and originals at consistent points and verify restores. A single-host Compose deployment does not provide host failover.

The versioned migration is checked against the SQLAlchemy metadata. Pytest covers extraction, job retries, source validation, registration and sessions, assignments, student isolation, native pgvector retrieval when configured, and abstention. Playwright exercises the administrator-to-student flow in a browser. Live provider answer quality and capacity should be validated with a representative course before a wider rollout.
