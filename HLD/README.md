# Practice Desk architecture

One Docker image builds the React client and packages the API and Python worker. In the combined deployment, the queue supervisor runs in a thread alongside Uvicorn. It starts one child at a time. Separate worker deployments can run python -m app.worker instead. Each processing stage runs in a short-lived child with a deadline. The browser can ask questions about published documents while the worker handles a scan. Postgres is the system of record. There is no in-memory job queue.

```mermaid
flowchart LR
  subgraph Browser
    A[Accountant]
    B[Client user]
  end
  subgraph Web["FastAPI · authentication and policy"]
    Gate[Session → active firm member → client grant]
    U[Upload]
    V[Viewer and export]
    C[Chat and bounded cache]
  end
  A & B --> Gate
  Gate --> U & V & C
  subgraph PG["Postgres · durable state"]
    M[Users, firms, members and client grants]
    subgraph Tenant["Firm A"]
      subgraph Client["Client A1"]
        J[Documents, bytes and leases]
        E[Extraction JSON and page anchors]
        I[Ready chunks, vectors and index version]
        T[Per-user conversation turns]
      end
      S[Separate client A2]
    end
    F[Separate firm B]
  end
  Gate --> M
  U --> J
  J --> W[Fair worker claim]
  W --> X[Page routing, Tesseract, validation]
  X --> E
  E --> Y[Clause and row indexing]
  Y -->|atomic commit| I
  C -->|filtered full text and vector ranks| I
  C --> T
  E & J --> V
  X -. scanned pages .-> P[Optional Gemini]
  Y -. batches .-> P
  C -. query and top excerpts .-> P
```

The tenant boxes describe logical partitions in shared tables. Every external client route resolves the active membership and workspace. A composite foreign key prevents a chunk from pointing to a document in a different client. A worker is trusted to process multiple firms. It receives an internally claimed job and can write only while its generation owns the row. Access is enforced in the application. The database connection itself is privileged. Production hardening should add row-level security and split API and worker database roles.

## Capacity model

These are sizing assumptions, not benchmarks. Assume 5,000 registered accountants, 1,000 active on a weekday, 150 simultaneously active, 10 new documents and 30 questions per active person over eight busy hours. That is 10,000 documents and 30,000 questions per day, averaging 0.35 uploads/s and 1.04 queries/s. A fivefold burst implies 1.74 uploads/s and 5.21 queries/s. At four pages each and 30% scans, expect 12,000 OCR pages/day. At an assumed two CPU-seconds per scanned page that is 6.7 CPU-hours per day. A fivefold peak needs 4.2 busy cores for OCR alone. Start load testing with seven OCR cores at 65% utilization plus separate digital extraction and indexing capacity. Measure actual startup, deskew, rendering and model latency before committing spend.

At 1 MiB per original, daily ingress approaches 10 GiB. At 40 passages per document and 768 float32 coordinates per passage, raw vectors alone add about 1.14 GiB/day, before text, JSON, WAL, indexes and replicas. Free capacity cannot sustain that production load. The 50-PDF limit applies per workspace. Even a single maximum-size workspace may exceed a free database quota. The demo is for small synthetic samples. Monitor provider limits and reject excess before a production deployment.

## Scaling and operations

- Separate web replicas from workers by running Uvicorn and the worker module independently. Keep a shared database and use a pooled connection URI. Each API process can use up to seven connections. Budget the sum across replicas, worker parents, stage children and migrations.
- A scheduler locks the least recently served eligible firm, skips busy rows, and claims one due document. The default of one active stage per firm bounds OCR and indexing together. Long PDFs can still occupy one worker until stage completion. Increase parallel consumers first. For stronger fairness split extraction into checkpointed page jobs with firm-weighted round robin.
- Track age of oldest due document by firm and stage, arrival versus completion rate, heartbeat lag, lease expirations, attempts, permanent failures, queue wait p95 and OCR seconds/page. Investigate when age exceeds two minutes for five minutes, or arrivals consistently exceed completions. These are proposed alerts. The prototype exposes database state and minimal logs.
- Measure search p50/p95 split into DB, embedding and selection, cache reuse, zero-result fraction and invalid citations. Investigate SQL p95 over 300 ms with query plans, pool wait and per-client chunk counts. Measure provider latency separately. No end-to-end latency SLA is claimed.
- Exact cosine ranking scans the eligible subset. It avoids approximation errors on small tenants. The GIN index can support lexical search, but the materialized boundary may force an intermediate scan. Profile before changing plans. At scale, partition by tenant groups and benchmark filtered HNSW against an exact baseline for recall and memory.
- Postgres bytes simplify atomic writes and restart recovery. Move originals to encrypted object storage with tenant-specific object keys, checksum verification and orphan cleanup as volume grows. Keep access checks in the API even if issuing short-lived signed URLs.
- Bound remote calls and stop hung stage processes. A configured provider failing during extraction or indexing leaves the new file unpublished and schedules bounded retries. Query embedding failure falls back to lexical ranking. Selection failure falls back to retrieved excerpts. Previously published evidence remains available. A model switch requires reindexing for matching vectors. Limit provider concurrency and add quota-aware batching before a larger rollout.
- Production backups need point-in-time restoration tests, retention and deletion policies. PostgreSQL contains source files, excerpts, questions and answers. Restrict access accordingly. For this prototype use synthetic inputs only.

## Queue inspection

```sql
SELECT firm_id, stage, status, count(*) AS jobs, min(due) AS oldest_due,
       count(*) FILTER (WHERE lease_until < now()) AS expired
FROM documents WHERE status <> 'Ready'
GROUP BY firm_id, stage, status ORDER BY oldest_due;
```

Only an authorized operator should run cross-firm diagnostics. No customer-facing route exposes them.
