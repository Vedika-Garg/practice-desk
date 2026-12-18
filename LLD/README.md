# Implementation and API contract

## Entity model

```mermaid
erDiagram
  USERS ||--o{ SESSIONS : owns
  USERS ||--o{ MEMBERSHIPS : has
  FIRMS ||--o{ MEMBERSHIPS : admits
  FIRMS ||--o{ INVITATIONS : issues
  FIRMS ||--o{ CLIENTS : owns
  MEMBERSHIPS ||--o{ CLIENT_ASSIGNMENTS : holds
  CLIENTS ||--o{ CLIENT_ASSIGNMENTS : permits
  CLIENTS ||--o{ DOCUMENTS : contains
  DOCUMENTS ||--|| BLOBS : stores
  DOCUMENTS ||--o| EXTRACTIONS : produces
  DOCUMENTS ||--o{ CHUNKS : indexes
  CLIENTS ||--o{ TURNS : scopes
  USERS ||--o{ TURNS : owns
```

The database migrations are authoritative. SQLAlchemy ORM models cover identity. Core metadata describes the document repository. Documents double as jobs, enforcing one durable job per file. One extraction JSONB row holds a document's ordered pages, OCR words, fields, warnings, table rows and evidence map. A turn stores the question and cited response JSON under a user, firm, client and conversation UUID.

## Request policy

Browser sessions have 12-hour expiry. Login and signup issue opaque random cookies. Postgres retains SHA-256 digests only. Argon2id hashes passwords. Same-origin mutations require the X-Desk header set to 1 and cookies use HttpOnly, SameSite=Lax and Secure by default. Keep CORS restricted. A signup makes no membership. Only a matching signed-in email and one-use, 24-hour invitation code authorize joining. Deliver that code privately. Ownership of email is not separately verified.

Owners and admins see the firm's clients. Only owners invite admins. Accountants require explicit grants. Client users are limited to one assignment per firm by a partial unique index. They can upload, read status, chat and view cited pages. They cannot export, download original files, retry or inspect structured extraction. Role and membership are checked against live database rows on each request. Accountants can retry within assignments. Conversation history also requires the original user ID. The client component remounts with a new random conversation when the selected client changes.

## Endpoints

Use /api as the prefix. F means /firms/{firm_id}, C means F/clients/{client_id}, D means C/documents/{document_id}. Supply UUIDs. Open /docs or see [the generated OpenAPI contract](openapi.json). JSON numbers representing money are serialized as decimal strings. Null denotes absence.

| Method and path | Input | Output |
| --- | --- | --- |
| POST /signup, /login | email, password (10–128 chars) | id, email and session cookie |
| POST /logout | none | signed_out |
| GET /me | session | email and firms with role |
| POST /firms | name | new practice and owner membership |
| GET or POST F/clients | name on create | visible list or one created client |
| GET C | none | id, name, firm_id, role |
| GET F/members | manager | member IDs, email, role and assigned client IDs |
| POST F/invitations | email, role, optional client_id | one-time token |
| POST /accept | token | membership ID and firm ID |
| PUT or DELETE C/members/{member_id} | manager | assigned boolean |
| POST C/documents | multipart repeated files, optional inject=true | 202 array of filename, id, duplicate or per-file error |
| GET C/documents or GET D | none | status list or single document |
| GET D/original | staff | attachment in validated media type |
| GET D/extraction | staff, optional download=true | [extraction JSON](extraction.schema.json) |
| GET D/pages/{page} | 1-based number | original image or rendered PDF page |
| POST D/retry | staff, failed documents only | stable document ID |
| POST C/chat | question, conversation UUID, optional document_id | answer, citations, model, lexical_only, cache, index_version |
| GET C/chat/{conversation} | signed-in owner of turns | chronological question and response pairs |

Missing session returns 401. Out-of-scope resources return 404. Missing write header or restricted operations return 403. Conflicts return 409. Oversized HTTP requests return 413. Invalid inputs and entirely rejected batches return 422. A mixed batch returns per-file results. No client may select an unpublished document as the chat filter.

## Processing sequence

```mermaid
sequenceDiagram
  actor User
  participant API
  participant DB as PostgreSQL
  participant W as Worker
  participant P as OCR or Gemini
  User->>API: POST files with cookie and client path
  API->>DB: Check membership and grant, lock client
  API->>DB: Check SHA and quota, insert document and bytes
  DB-->>API: Commit
  API-->>User: 202 and stable ID
  W->>DB: Claim eligible firm and job, bump generation
  W->>P: Route pages, recognize difficult content
  W->>DB: Fence, upsert extraction, queue indexing
  W->>DB: Claim indexing generation
  W->>P: Embed passages if configured
  W->>DB: Fence, replace chunks, set Ready, bump version, commit
  User->>API: Question with client scope
  API->>DB: Reauthorize and read index version
  API->>DB: Rank eligible chunks on a cache miss
  API-->>User: Answer, evidence and source pages
```

```mermaid
stateDiagram-v2
  [*] --> Queued
  Queued --> Processing: stage claimed
  Processing --> Queued: extraction committed, queue indexing
  Processing --> Queued: transient failure, due later
  Processing --> Processing: expired lease reclaimed
  Processing --> Ready: indexing transaction commits
  Processing --> Failed: permanent error or exhausted attempts
  Failed --> Queued: manual retry of failed stage
```

Status is separate from stage. An extraction checkpoint resets the attempt counter for indexing. A stage may run at most three times before manual intervention. Backoff is five then ten seconds plus less than two seconds of jitter. The lease lasts 120 seconds and the supervisor renews it every 20 seconds. A lost generation cannot checkpoint, publish or mark failure. A final expired attempt is marked Failed during the next poll. The stage deadline defaults to 900 seconds. The combined deployment prioritizes queued indexing within the selected firm. The supervisor passes the document to an isolated extraction child using unnamed temporary files and checkpoints only after that child succeeds. Image recognition uses overlapping strips with a single owner for each detected box. For cgroup v2 hosts the Docker default WORKER_TOTAL_MIB=468 monitors combined anonymous and kernel memory during work. Above that budget the supervisor stops the child and records a bounded retry. Sampling cannot guarantee protection from sudden spikes.

Uniqueness on client_id and sha256 protects exact duplicates. The client lock serializes count and insert. A foreign key on firm, client and document binds chunks to their source. The final transaction publishes all chunks, Ready and a new client version. A maintenance deletion triggers invalidation and removes turns citing the deleted document. No deletion endpoint is exposed.

## Citation and ranking contract

The SQL materializes rows for the authorized firm, client, Ready status, optional file and identifier constraints. It ranks up to 80 lexical and 80 cosine candidates, sums 1/(60 + rank) for each list, and returns up to 80 fused candidates. The general selector sees at most 14 shortened candidates and headings. It returns integer positions. Out-of-range positions are discarded. Returned quotes come from the selected database rows. Party and amount lookups retrieve the exact scoped chunk matching the extraction anchor. They do not accept arbitrary text supplied by a model.

Each citation includes the chunk id, document_id, filename, page, passage, heading and evidence. Evidence contains document_id, page, method, anchor and optional normalized [left, top, right, bottom] in the original page reference frame. The viewer converts those fractions to percentages. Model-only text has an anchor and no invented rectangle. Row evidence applies to its cells. A full-page rectangle marks unresolved image review, not a precise word.

The context cache key includes firm, client, lowercase whitespace-normalized question, optional document, index version, embedding model, chat model and prompt version. Per-process LRU capacity is 256 with a 300-second TTL. Conversations and responses remain user-specific. The cache only reuses retrieved passages under shared client access. Deploy a new prompt version with a new key.
