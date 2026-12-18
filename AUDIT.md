# Submission audit

| Brief area | Evidence | Status |
| --- | --- | --- |
| Self-service practice, invitation, assigned clients, four roles | app/access.py, main.py, isolation tests and two-profile Chrome run | Local pass. Manual one-time code delivery |
| Firm and client scoping | Shared dependency, composite keys and endpoint denial tests | Local pass. No database row-level policy |
| PDF, JPEG, PNG, batches, limits, damage | documents.py, pages.py, quota and recovery checks | Local pass on supplied formats. Large-file stress tests outstanding |
| Page text, tables, handwriting and anchors | pages.py, extract.py, Desk.tsx, evaluation | Partial. Marked handwriting errors, heuristic layout and limited untested layouts |
| Invoice data, missing versus zero and reconciliation | Decimal checks, observed discrepancies, credit and handling tests | Local pass for tested cases. Incomplete rows require review |
| Background acknowledgement, publication and recovery | worker.py, failure injection, partial-write and lease tests | Local pass. Full host restart under load outstanding |
| Scale design | HLD/README.md | Assumptions and plan, not measured production capacity |
| Ready-only question answering and citations | search.py, agreement and separate-party tests, browser highlight | Local pass for demonstrated questions. General language and conflicts use heuristics |
| Repeat-query reuse, cache invalidation | Versioned cache, filter and deletion tests | Local pass |
| Repeatable evaluation and explanation | EVALUATION.md, IMPLEMENTATION.md and DEMO.md | Local and hosted observations recorded |
| Top-level design folders | HLD and LLD, API, schema and sequence diagrams | Included |
| Temporary demo accounts | Seeded two firms, verified all four logins and visible client counts | Hosted on Render Free |
| External Gemini | Optional provider, schema validation and timeout handling | No project key or quota available for live verification |
| Docker and managed host | Dockerfile, Compose, render.yaml, CI definition | Render built and deployed the Docker image. Local Docker execution unverified |
| Public URL, repo and exact SHA | [Hosted app](https://practice-desk-o98t.onrender.com), see EVALUATION.md for tested revision | Private GitHub repository. Publication and submission await owner approval |
| Confidentiality and disclosure | Ignored environment files, no sample binary uploads in Git, server-side settings, README | History and tracked files reviewed. Repeat if files change before publication |

Do not submit a localhost link. Confirm reviewer access to the hosted service from a signed-out browser, provide temporary credentials in the private form, and keep the repository and deployment available throughout review.
