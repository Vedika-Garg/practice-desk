# Practice Desk QA

## Release verification on 18 December 2026

[Render Free, Singapore](https://practice-desk-o98t.onrender.com) deployed 9e5e86b5ea65421715ece7fa5084e33f25b5d2ac. Local OCR and search were enabled. The older results below are historical.

### Security and release checks

| Check | Expected | Observed | Pass/fail |
|---|---|---|---|
| Hosted anonymous session and new signup | Denied session, signup has no memberships | 401 and empty firms | PASS |
| Session cookie | Secure, HttpOnly, SameSite | Secure, HttpOnly, Lax on four accounts | PASS |
| Direct access to workspace, list, job, original, page, JSON and chat | Owner allowed, unassigned accountant, sibling client and other firm denied | Owner 7/7 HTTP 200, restricted accounts 21/21 HTTP 404 | PASS |
| Hosted failure simulation | Hidden and rejected | Session flag false and owner injection HTTP 403, frontend build and conditional rendering reviewed | PASS |
| Duplicate upload during other work | Same ID and accessible prior evidence | Same ID, duplicate true, steel query miss then hit | PASS |
| Dependency checks | No known issues returned | npm audit, pip-audit on direct pins and local environment clean after local pip and setuptools updates. pip check passed | PASS |
| Secrets | No embedded credentials | Reachable history and working files checked for known demo passwords, token and private key patterns. Matches were empty configuration, generators, type declarations and environment references | PASS |
| Fixture literals | No matches in application code | 44 files, 1,025 patterns, zero matches | PASS |
| Regression tests | No failures | 30 passed with one Starlette test transport deprecation warning | PASS |

The security checks cover the listed routes and patterns. They exclude a full penetration test, OS package audit and hosted image dependency inventory. The local virtual environment used pip 26.3.1 and setuptools 84.2.1 for the final audit.

### Live fixture run

Fresh account, four separate client workspaces, HTTP uploads and downloads, no reuse of prior document IDs. See the first hosted procedure below for field order.

| Check | Expected | Observed | Pass/fail |
|---|---|---|---|
| E1 Steel (ID, pages, rows, net, IGST, total, mismatch) | NST-441, 2, 30, 95260.00, 17146.80, 112406.80, False | NST-441, 2, 30, 95260.00, 17146.80, 112406.80, False | PASS |
| E2 Timber (printed, computed, difference, warning, OCR pages, note pages) | CT-205, 2, 24, 232036.00, 41766.48, 273877.48, 273802.48, 75.00, True, 2, 2 | CT-205, 2, 24, 232036.00, 41766.48, 273877.48, 273802.48, 75.00, True, 2, 2 | PASS |
| E3 Footwear | DS-119, 1, 14, 432575.02, Dockstep Industrial Footwear, Lockstep Footwear Works | DS-119, 1, 14, 432575.02, Dockstep Industrial Footwear, Lockstep Footwear Works | PASS |
| E4 Distributor | RM-071, 2, 27, 102288.30, Rivetlane Metals Distribution, Arcbeam Rolling Works | RM-071, 2, 27, 102288.30, Rivetlane Metals Distribution, Arcbeam Rolling Works | PASS |
| E5 Credit | credit_note, CN-RM-071, RM-071, 12, -2102.76 | credit_note, CN-RM-071, RM-071, 12, -2102.76 | PASS |
| E6 Registration | Arcbeam Rolling Works, 05DEMOX0105A1ZX, Manufacturer copy - not the seller | Arcbeam Rolling Works, 05DEMOX0105A1ZX, Manufacturer copy - not the seller | PASS |
| E7 Register | 7, 173, {'B2B': 119, 'AMEND': 20, 'CREDIT': 21, 'B2C': 13}, 636798.00, 114623.64, 751421.64 | 7, 173, {'B2B': 119, 'CREDIT': 21, 'AMEND': 20, 'B2C': 13}, 636798.00, 114623.64, 751421.64 | PASS |
| E8 Notice (table sizes incl headers, deadline, p2 note) | [(15, 5), (17, 5)], None, Logger export missing - ask depot | [(15, 5), (17, 5)], None, Logger export missing - ask depot | PASS |
| E9 Agreement pages, full sections | 24, 24 | 24, 24 | PASS |
| E10 Mixed (methods, rows, exact full rows, note, strike review) | True, True, 14, 14, True, True | True, True, 14, 14, True, True | PASS |
| E11 Handling | JT-2026-014, 11590.00, 300.00, 11890.00, False | JT-2026-014, 11590.00, 300.00, 11890.00, False | PASS |
| E12 Scan (difference, mismatch, ink, localized review) | QP-2026-031, 3, 3240.00, 3250.00, 10.00, True, Recheck freight, True | QP-2026-031, 3, 3240.00, 3250.00, 10.00, True, Recheck freight, True | PASS |
| E13 Rotated (ID, pages, degrees, page subtotal, total, warning) | CT-205, 1, 270, 139876.00, None, True | CT-205, 1, 270, 139876.00, None, True | PASS |
| E14 Damaged (size, status, stage, message, other jobs) | 59, Failed, extraction, Truncated PDF: end marker missing, True | 59, Failed, extraction, Truncated PDF: end marker missing, True | PASS |
| E15 Standalone first page PNG | [1, 'CT-205', 16, '139876.00', None, True] | [1, 'CT-205', 16, '139876.00', None, True] | PASS |
| Q1 Who supplied our steel stock, timber and safety shoes? | Northforge Steelworks, Cedarline Timber Company, Dockstep Industrial Footwear | Seller (steel) — Northforge Steelworks / Seller (timber) — Cedarline Timber Company / Seller (safety) — Dockstep Industrial Footwear (steel p1, steel p2, timber p1, timber p2, safety p1) | PASS |
| Q2 What GSTIN is listed for the timber supplier? | 05DEMOX0205T1ZX | Seller (timber) — Cedarline Timber Company · GSTIN 05DEMOX0205T1ZX (timber p1, timber p2) | PASS |
| Q3 What is Lockstep Footwear Works' GSTIN? | Not found in the indexed documents | Not found in the indexed documents (no citations) | PASS |
| Q4 What is Arcbeam's GSTIN? | Not found in the indexed documents | Not found in the indexed documents (no citations) | PASS |
| Q5 Who supplied our steel, who manufactured it, and what is the manufacturer's GSTIN? | Rivetlane supplies, Arcbeam manufactures, registration 05DEMOX0105A1ZX | Seller (steel) — Rivetlane Metals Distribution / Manufacturer — Arcbeam Rolling Works / Registrant — Arcbeam Rolling Works · GSTIN 05DEMOX0105A1ZX (steel p1, steel p2, manufacturer p1) | PASS |
| Q6 What GSTIN does Mallowleaf Events use? | Multiple cited IDs including 05DEMOX0830D1ZX and 05DEMOX0837D1ZX | Multiple GSTINs appear in the register. / 05DEMOX0858D1ZX / 05DEMOX0879D1ZX / 05DEMOX0844D1ZX / 05DEMOX0837D1ZX / 05DEMOX0865D1ZX / 05DEMOX0851D1ZX / 05DEMOX0830D1ZX / 05DEMOX0872D1ZX (GST p4, GST p6, GST p2, GST p1, GST p5, GST p3) | PASS |
| Q7 What is the claim deadline for a delayed temperature-controlled shipment? | Schedule C p13, 14 calendar days after scheduled delivery overrides p1 (30 days) | Applicable exception. The parties agree that for a delayed temperature-controlled shipment, a remedy request must be received within 14 calendar days after the scheduled delivery date / The notice does not specify a filing deadline. / The cited exception overrides this general rule. The parties agree that standard-delay remedy requests must be received within 30 calendar days after scheduled delivery (cold p1, vendor p13, vendor p1) | PASS |
| Q8 Does the service notice state a different deadline? | No deadline in notice, agreement governs, cite both | The notice does not specify a filing deadline. / Applicable exception. The parties agree that for a delayed temperature-controlled shipment, a remedy request must be received within 14 calendar days after the scheduled delivery date / The cited exception overrides this general rule. The parties agree that standard-delay remedy requests must be received within 30 calendar days after scheduled delivery (cold p1, vendor p13, vendor p1) | PASS |
| Q9 What is the penalty interest rate for late payment? | Not found in the indexed documents | Not found in the indexed documents (no citations) | PASS |
| Citation images | All distinct references resolve | 17 of 17 returned an image from the cited document | PASS |
| Merged quantity and unit | Every timber row has both values | PDF 24/24, PNG 16/16, rotated JPEG 16/16. Recovered cells read 5 EA. Five affected older copies reprocessed to Ready with zero missing quantities | PASS |
| Two new PDFs outside the pack | Different sellers and invoice IDs, USD 13 + 15 + 1.50 shipping | QA-90217 Willow Grove Stationery and QA-90343 River Bend Supplies, each dated 2026-09-17, subtotal 28.00, total 29.50, no warnings | PASS |
| Same filename and cache | Duplicate bytes reuse ID, different bytes create distinct IDs, only Ready documents visible | Both duplicates reused IDs. Two distinct documents named purchase.pdf. Miss then hit with one seller, hit with one during Processing, miss with both after publication | PASS |

**24/24 fixture and question checks passed.** Fourteen files reached Ready, one failed as expected. The highest observed worker stage reading was 377 MiB of 512 MiB. This is a limited demo workload. Crash injection, partial transaction visibility and 20-file fairness were tested locally in the 36/36 run below.

The quantity fix uses neighbouring rows to locate a repeated unit and rereads pixels to its left when the OCR token merges a digit and letters. It preserves the first reading and avoids deriving quantity from price. The next improvement is to measure cell-level precision and abstention across more unseen scans with skew, faded ink and multi-digit quantities.

## Earlier live verification on 18 December 2026

Render Free, Singapore, commit 6195474704820722516d2d52124b66dab8e16a87, Neon PostgreSQL 16 with pgvector, local OCR and retrieval. Gemini was disabled. This is a functional test on the free instance, not a production capacity guarantee.

Earlier Render events recorded 512 MiB out-of-memory kills during document processing. The combined deployment now shares the server process with the queue supervisor, runs extraction in a child without the web framework and database drivers, releases image buffers earlier and processes ink in overlapping strips. Selectable PDFs use text coordinates and a geometric table fallback. Indexing gets priority within a firm. The UI retries interrupted reads and retains last-known document status on a temporary outage. It does not replay writes.

### Hosted procedure

Upload the four synthetic folders through the document API into separate authorized workspaces. Poll document IDs until terminal, download the actual extraction JSON, ask the nine questions below and open each distinct citation image. Repeat in fresh workspaces to avoid deduplication against earlier results. Column labels and field order follow the strict local review below. The extra standalone PNG check lists page count, invoice number, item count, page subtotal, invoice total and missing-total warning.

The first pass spanned two releases. Its monitoring client reached its waiting limit and later retried a connection error. Polling resumed against the stored jobs. All 15 fixture outcomes, nine questions and 16 distinct page-image links passed. The results below come from a separate fresh tenant on the final build.

**24 of 24 passed.** All 14 valid files reached Ready, the 59-byte PDF failed at extraction and all nine questions passed. All 17 distinct cited page images in this run returned images. Render reported no further server failures during this run. The largest sampled Render memory reading at 30-second resolution was about 309 MiB of 512 MiB. This is a sampled value and may miss brief peaks.

| Check | Expected | Observed | Pass/fail |
|---|---|---|---|
| E1 Steel (ID, pages, rows, net, IGST, total, mismatch) | NST-441, 2, 30, 95260.00, 17146.80, 112406.80, False | NST-441, 2, 30, 95260.00, 17146.80, 112406.80, False | PASS |
| E2 Timber (printed, computed, difference, warning, OCR pages, note pages) | CT-205, 2, 24, 232036.00, 41766.48, 273877.48, 273802.48, 75.00, True, 2, 2 | CT-205, 2, 24, 232036.00, 41766.48, 273877.48, 273802.48, 75.00, True, 2, 2 | PASS |
| E3 Footwear | DS-119, 1, 14, 432575.02, Dockstep Industrial Footwear, Lockstep Footwear Works | DS-119, 1, 14, 432575.02, Dockstep Industrial Footwear, Lockstep Footwear Works | PASS |
| E4 Distributor | RM-071, 2, 27, 102288.30, Rivetlane Metals Distribution, Arcbeam Rolling Works | RM-071, 2, 27, 102288.30, Rivetlane Metals Distribution, Arcbeam Rolling Works | PASS |
| E5 Credit | credit_note, CN-RM-071, RM-071, 12, -2102.76 | credit_note, CN-RM-071, RM-071, 12, -2102.76 | PASS |
| E6 Registration | Arcbeam Rolling Works, 05DEMOX0105A1ZX, Manufacturer copy - not the seller | Arcbeam Rolling Works, 05DEMOX0105A1ZX, Manufacturer copy - not the seller | PASS |
| E7 Register | 7, 173, {'B2B': 119, 'AMEND': 20, 'CREDIT': 21, 'B2C': 13}, 636798.00, 114623.64, 751421.64 | 7, 173, {'B2B': 119, 'CREDIT': 21, 'AMEND': 20, 'B2C': 13}, 636798.00, 114623.64, 751421.64 | PASS |
| E8 Notice (table sizes incl headers, deadline, p2 note) | [(15, 5), (17, 5)], None, Logger export missing - ask depot | [(15, 5), (17, 5)], None, Logger export missing - ask depot | PASS |
| E9 Agreement pages, full sections | 24, 24 | 24, 24 | PASS |
| E10 Mixed (methods, rows, exact full rows, note, strike review) | True, True, 14, 14, True, True | True, True, 14, 14, True, True | PASS |
| E11 Handling | JT-2026-014, 11590.00, 300.00, 11890.00, False | JT-2026-014, 11590.00, 300.00, 11890.00, False | PASS |
| E12 Scan (difference, mismatch, ink, localized review) | QP-2026-031, 3, 3240.00, 3250.00, 10.00, True, Recheck freight, True | QP-2026-031, 3, 3240.00, 3250.00, 10.00, True, Recheck freight, True | PASS |
| E13 Rotated (ID, pages, degrees, page subtotal, total, warning) | CT-205, 1, 270, 139876.00, None, True | CT-205, 1, 270, 139876.00, None, True | PASS |
| E14 Damaged (size, status, stage, message, other jobs) | 59, Failed, extraction, Truncated PDF: end marker missing, True | 59, Failed, extraction, Truncated PDF: end marker missing, True | PASS |
| E15 Standalone first page PNG | [1, 'CT-205', 16, '139876.00', None, True] | [1, 'CT-205', 16, '139876.00', None, True] | PASS |
| Q1 Who supplied our steel stock, timber and safety shoes? | Northforge Steelworks, Cedarline Timber Company, Dockstep Industrial Footwear | Seller (steel) — Northforge Steelworks / Seller (timber) — Cedarline Timber Company / Seller (safety) — Dockstep Industrial Footwear (steel p1, steel p2, timber p1, timber p2, safety p1) | PASS |
| Q2 What GSTIN is listed for the timber supplier? | 05DEMOX0205T1ZX | Seller (timber) — Cedarline Timber Company · GSTIN 05DEMOX0205T1ZX (timber p1, timber p2) | PASS |
| Q3 What is Lockstep Footwear Works' GSTIN? | Not found in the indexed documents | Not found in the indexed documents (no citations) | PASS |
| Q4 What is Arcbeam's GSTIN? | Not found in the indexed documents | Not found in the indexed documents (no citations) | PASS |
| Q5 Who supplied our steel, who manufactured it, and what is the manufacturer's GSTIN? | Rivetlane supplies, Arcbeam manufactures, registration 05DEMOX0105A1ZX | Seller (steel) — Rivetlane Metals Distribution / Manufacturer — Arcbeam Rolling Works / Registrant — Arcbeam Rolling Works · GSTIN 05DEMOX0105A1ZX (steel p1, steel p2, manufacturer p1) | PASS |
| Q6 What GSTIN does Mallowleaf Events use? | Multiple cited IDs including 05DEMOX0830D1ZX and 05DEMOX0837D1ZX | Multiple GSTINs appear in the register. / 05DEMOX0872D1ZX / 05DEMOX0858D1ZX / 05DEMOX0879D1ZX / 05DEMOX0851D1ZX / 05DEMOX0830D1ZX / 05DEMOX0844D1ZX / 05DEMOX0837D1ZX / 05DEMOX0865D1ZX (GST p6, GST p4, GST p3, GST p1, GST p2, GST p5) | PASS |
| Q7 What is the claim deadline for a delayed temperature-controlled shipment? | Schedule C p13, 14 calendar days after scheduled delivery overrides p1 (30 days) | Applicable exception. The parties agree that for a delayed temperature-controlled shipment, a remedy request must be received within 14 calendar days after the scheduled delivery date / The notice does not specify a filing deadline. / The cited exception overrides this general rule. The parties agree that standard-delay remedy requests must be received within 30 calendar days after scheduled delivery (cold p1, vendor p13, vendor p1) | PASS |
| Q8 Does the service notice state a different deadline? | No deadline in notice, agreement governs, cite both | The notice does not specify a filing deadline. / Applicable exception. The parties agree that for a delayed temperature-controlled shipment, a remedy request must be received within 14 calendar days after the scheduled delivery date / The cited exception overrides this general rule. The parties agree that standard-delay remedy requests must be received within 30 calendar days after scheduled delivery (cold p1, vendor p13, vendor p1) | PASS |
| Q9 What is the penalty interest rate for late payment? | Not found in the indexed documents | Not found in the indexed documents (no citations) | PASS |

### Additional verification

| Check | Expected | Observed | Result |
|---|---|---|---|
| Health, frontend, JavaScript and CSS | HTTP 200 | All four returned 200 | PASS |
| Login | Scoped account access | All four demo roles signed in | PASS |
| Restricted URLs | Owner allowed, unassigned accountant, sibling client and other firm denied | Seven owner reads returned 200, all 21 unauthorized reads returned 404 | PASS |
| Duplicate bytes | Reuse document ID | Same ID and duplicate flag | PASS |
| Search during processing | Only Ready citations, reuse on repeat | Cited indexed distributor, miss then hit | PASS |
| Browser request helper, simulated locally | Retry transient reads only | HTML error recovery, no POST replay, immediate 403 handling | PASS |
| Local regressions | No failures | 29 passed, one Starlette test transport deprecation warning | PASS |

The earlier worker kill and rollback tests below were local. No production process was deliberately killed. The damaged sample is deliberately retained as Failed to demonstrate the extraction error. Slow or sleeping free instances can take time to respond.

## Strict review on 17 December 2026

**36 of 36 checks passed** across 14 extraction cases, 9 retrieval questions and 13 reliability and isolation cases. The separate regression suite reported 29 passed, 1 warning in 170.65s (0:02:50). The warning concerns the Starlette HTTPX test transport. The TypeScript and Vite production build passed. Alembic reported no pending schema changes.

The baseline passed 26 of 36 checks. The final table uses a fresh local PostgreSQL database, real HTTP requests to Uvicorn, real worker subprocesses, pgvector, Tesseract and RapidOCR. No hosted service or live Gemini key was used. The numbers apply to the supplied synthetic files and one newly generated invoice. They do not estimate performance on arbitrary documents.

### What changed

- E2, E6 and E10 exposed errors in full-line OCR. A colour-based second pass reads localized ink. The receiving log now groups cells by geometry, retries unclear numeric crops and checks truncated decision words against the first OCR pass. Uncertain readings remain flagged. The two timber pages were checked for “Recheck freight - hold for review”. The receiving log was checked for “Cross-check logger before closing case. No deadline noted here.” and all 14 quantity, decision and remark triples against the scan.
- E8 exposed sorting by horizontal baseline on angled annotations. The parser now keeps tilted PDF spans together and exports detected table cells. The notice has 14 and 16 data rows plus headers. The agreement governs the deadline.
- E12 had only a page-level fallback. Connected ink strokes now get a localized review warning without inventing text. E13 had a page subtotal only in the transcript. It is now stored on the validated output page with its own evidence. An intermediate run caught an update to a discarded input dictionary.
- Q3, Q5 and Q6 exposed role confusion and false matches on filler words. Named GSTIN lookups require party evidence. Manufacturer lookups suppress unrelated seller IDs. Register answers expose distinct matches with citations.
- R13 exposed missing table and payment labels. The parser recognizes units, unit cost and balance due. The test generates a PDF with different headings, currency, shipping and row layout.

### Results repeated on 18 December at 9e5e86b

Amounts are decimal currency units. For E1–E4 the first fields are invoice ID, page count and item count. E2 also checks net, tax, printed amount, calculated amount, difference and warning. E10 checks PDF text on page one and OCR on page two. Citation links were resolved through the API and matched to scoped, stored passages. Q7 and Q8 show shortened answer excerpts. R8–R10 check original, image, export, citation page, history, job status, listing and a mismatched workspace path. R10 also attempts upload.

| Check | Expected | Observed | Pass/fail |
|---|---|---|---|
| E1 Steel (ID, pages, rows, net, IGST, total, mismatch) | NST-441, 2, 30, 95260.00, 17146.80, 112406.80, False | NST-441, 2, 30, 95260.00, 17146.80, 112406.80, False | PASS |
| E2 Timber (printed, computed, difference, warning, OCR pages, note pages) | CT-205, 2, 24, 232036.00, 41766.48, 273877.48, 273802.48, 75.00, True, 2, 2 | CT-205, 2, 24, 232036.00, 41766.48, 273877.48, 273802.48, 75.00, True, 2, 2 | PASS |
| E3 Footwear | DS-119, 1, 14, 432575.02, Dockstep Industrial Footwear, Lockstep Footwear Works | DS-119, 1, 14, 432575.02, Dockstep Industrial Footwear, Lockstep Footwear Works | PASS |
| E4 Distributor | RM-071, 2, 27, 102288.30, Rivetlane Metals Distribution, Arcbeam Rolling Works | RM-071, 2, 27, 102288.30, Rivetlane Metals Distribution, Arcbeam Rolling Works | PASS |
| E5 Credit | credit_note, CN-RM-071, RM-071, 12, -2102.76 | credit_note, CN-RM-071, RM-071, 12, -2102.76 | PASS |
| E6 Registration | Arcbeam Rolling Works, 05DEMOX0105A1ZX, Manufacturer copy - not the seller | Arcbeam Rolling Works, 05DEMOX0105A1ZX, Manufacturer copy - not the seller | PASS |
| E7 Register | 7, 173, {'B2B': 119, 'AMEND': 20, 'CREDIT': 21, 'B2C': 13}, 636798.00, 114623.64, 751421.64 | 7, 173, {'B2B': 119, 'CREDIT': 21, 'AMEND': 20, 'B2C': 13}, 636798.00, 114623.64, 751421.64 | PASS |
| E8 Notice (table sizes incl headers, deadline, p2 note) | [(15, 5), (17, 5)], None, Logger export missing - ask depot | [(15, 5), (17, 5)], None, Logger export missing - ask depot | PASS |
| E9 Agreement pages, full sections | 24, 24 | 24, 24 | PASS |
| E10 Mixed (methods, rows, exact full rows, note, strike review) | True, True, 14, 14, True, True | True, True, 14, 14, True, True | PASS |
| E11 Handling | JT-2026-014, 11590.00, 300.00, 11890.00, False | JT-2026-014, 11590.00, 300.00, 11890.00, False | PASS |
| E12 Scan (difference, mismatch, ink, localized review) | QP-2026-031, 3, 3240.00, 3250.00, 10.00, True, Recheck freight, True | QP-2026-031, 3, 3240.00, 3250.00, 10.00, True, Recheck freight, True | PASS |
| E13 Rotated (ID, pages, degrees, page subtotal, total, warning) | CT-205, 1, 270, 139876.00, None, True | CT-205, 1, 270, 139876.00, None, True | PASS |
| E14 Damaged (size, status, stage, message, other jobs) | 59, Failed, extraction, Truncated PDF: end marker missing, True | 59, Failed, extraction, Truncated PDF: end marker missing, True | PASS |
| Q1 Who supplied our steel stock, timber and safety shoes? | Northforge Steelworks, Cedarline Timber Company, Dockstep Industrial Footwear | Seller (steel) — Northforge Steelworks / Seller (timber) — Cedarline Timber Company / Seller (safety) — Dockstep Industrial Footwear (steel p1, steel p2, timber p1, timber p2, safety p1) | PASS |
| Q2 What GSTIN is listed for the timber supplier? | 05DEMOX0205T1ZX | Seller (timber) — Cedarline Timber Company · GSTIN 05DEMOX0205T1ZX (timber p1, timber p2) | PASS |
| Q3 What is Lockstep Footwear Works' GSTIN? | Not found in the indexed documents | Not found in the indexed documents (no citations) | PASS |
| Q4 What is Arcbeam's GSTIN? | Not found in the indexed documents | Not found in the indexed documents (no citations) | PASS |
| Q5 Who supplied our steel, who manufactured it, and what is the manufacturer's GSTIN? | Rivetlane supplies, Arcbeam manufactures, registration 05DEMOX0105A1ZX | Seller (steel) — Rivetlane Metals Distribution / Manufacturer — Arcbeam Rolling Works / Registrant — Arcbeam Rolling Works · GSTIN 05DEMOX0105A1ZX (steel p1, steel p2, manufacturer p1) | PASS |
| Q6 What GSTIN does Mallowleaf Events use? | Multiple cited IDs including 05DEMOX0830D1ZX and 05DEMOX0837D1ZX | Multiple GSTINs appear in the register. / 05DEMOX0858D1ZX / 05DEMOX0865D1ZX / 05DEMOX0844D1ZX / 05DEMOX0872D1ZX / 05DEMOX0851D1ZX / 05DEMOX0837D1ZX / 05DEMOX0830D1ZX / 05DEMOX0879D1ZX (GST p4, GST p5, GST p2, GST p6, GST p3, GST p1) | PASS |
| Q7 What is the claim deadline for a delayed temperature-controlled shipment? | Schedule C p13, 14 calendar days after scheduled delivery overrides p1 (30 days) | Applicable exception. The parties agree that for a delayed temperature-controlled shipment, a remedy request must be received within 14 calendar days after the scheduled delivery date / The notice does not specify a filing deadline. / The cited exception overrides this general rule. The parties agree that standard-delay remedy requests must be received within 30 calendar days after scheduled delivery (cold p1, vendor p13, vendor p1) | PASS |
| Q8 Does the service notice state a different deadline? | No deadline in notice, agreement governs, cite both | The notice does not specify a filing deadline. / Applicable exception. The parties agree that for a delayed temperature-controlled shipment, a remedy request must be received within 14 calendar days after the scheduled delivery date / The cited exception overrides this general rule. The parties agree that standard-delay remedy requests must be received within 30 calendar days after scheduled delivery (cold p1, vendor p13, vendor p1) | PASS |
| Q9 What is the penalty interest rate for late payment? | Not found in the indexed documents | Not found in the indexed documents (no citations) | PASS |
| R1 Repeat bytes | One document and one hit | Same ID True, citations 1 | PASS |
| R2 Reuse filename | Two documents | Distinct IDs True | PASS |
| R3 Concurrent upload | Only old source during processing, then both | Processing throughout query True, sources 1 then 2 | PASS |
| R4 Transient error | Retry to Ready, clean counts | Observed retry then Ready. Clean vs retry (rows, chunks, distinct ordinals) (3, 14, 14) vs (3, 14, 14) | PASS |
| R5 Kill during extraction | Reclaim, Ready, clean counts | Invisible at crash True, Ready generation 3, counts (3, 14, 14) | PASS |
| R6 Kill after insert | Invisible before commit, recover once | Invisible at crash True, Ready generation 3, counts (3, 14, 14) | PASS |
| R7 Cache | Miss, hit, miss with added evidence | ['miss', 'hit', 'miss'], sources 1 to 2 | PASS |
| R8 Unassigned accountant | All scoped routes deny | Visible firms 1, HTTP [404, 404, 404, 404, 404, 404, 404, 404] | PASS |
| R9 Other firm | All scoped routes deny | Visible firms 1, HTTP [404, 404, 404, 404, 404, 404, 404, 404] | PASS |
| R10 Sibling client | Read and upload denied | Visible firms 1, HTTP [404, 404, 404, 404, 404, 404, 404, 404, 404] | PASS |
| R11 20 scans ahead | B can query and finish before A drains | B query succeeded, started within 3.5s of poll, A outstanding at B start 20, at B Ready 19 | PASS |
| R12 Signup | No existing firm or data | Visible firms 0, HTTP [404, 404, 404, 404, 404, 404, 404, 404] | PASS |
| R13 Unseen layout | UQ-81276, Meadow Supply Ltd, 2026-11-07, USD, 22 + 1.25 = 23.25, two rows | ['UQ-81276', 'Meadow Supply Ltd', '2026-11-07', 'USD', '22.00', '1.25', '23.25', 2] | PASS |

### Reproduction and limits

Run the commands below from backend in a Python 3.11 environment with requirements-test.txt installed, English and OSD Tesseract data, and a local PostgreSQL instance with pgvector. Set FIXTURES to the unpacked root holding the four sorted folders. DATABASE_URL must point to a loopback PostgreSQL role with database creation privileges. The strict runner creates and drops its own randomly named database. Keep the raw file outside the repository because it contains document text. Use a new output filename each time.

~~~sh
python tests/strict_run.py /path/outside/repo/capture.json
python tests/strict_report.py /path/outside/repo/capture.json
python tests/fixture_audit.py /path/outside/repo/capture.json git
~~~

The retry case deliberately injects a transient timeout. The crash cases block extraction persistence and chunk insertion respectively, kill the worker process tree and restart it with the original lease settings. A real transaction rollback protects publication. The backlog test uses distinct scan bytes with differing metadata. It measures fairness through Firm B completion, without waiting for every remaining Firm A scan.

**Fixture audit.** The case-insensitive scan checked 1025 patterns across 41 application, schema and configuration files and found zero matches. It includes filenames, invoice references, party names, GSTINs, totals in different formats and the complete questions. Test files, the browser smoke test, documentation and the dependency lockfile were excluded. This is a literal scan, not a proof against every possible encoded value.

An earlier concurrent test attempt timed out under load. The in-process regression helper also lost a lease during a slow OCR pass while other suites were running. The production supervisor renews the lease separately. The final runs were scheduled sequentially. OCR remains fallible on other fields, including some merged quantity and unit tokens and a rotated scan's tax ID. The app flags those readings. The agreement check measures coverage and numbered headings, not character-by-character fidelity.

## Earlier verification history

The following observations predate the strict review. The table above supersedes earlier results for the same fixtures.


Local run with Python 3.11.9 on Windows, PostgreSQL 16.2, pgvector 0.6.2, Tesseract 5.5.4 and the local search provider. The full fixture suite returned **29 passed in 20.45 seconds**, with one deprecation warning about Starlette's HTTPX test transport. The tests use PostgreSQL savepoints to roll back test data. Separate Chrome runs used real API and worker processes on a disposable seeded database. See README for the exact commands. No hosted or live Gemini result is implied.

| Input and reproduction | Expected | Observed | Failure or qualification |
| --- | --- | --- | --- |
| Selectable invoice with handling, test_fixture_invoices | 3 rows, 11,890.00 due | 3 rows, 11,890.00, no mismatch | None |
| Two-page scanned invoice, same test | 24 rows, printed 273,877.48, difference 75.00 | 24 rows, printed total retained, 75.00 warning | A few quantity/unit tokens merged. They were flagged rather than back-calculated |
| Single-page scanned invoice | 3 rows, difference 10.00, freight note | 3 rows, 10.00 warning and handwritten freight text | Adjacent scribble is covered by image review, not a precise separate crop |
| Credit note | Reference original, retain negative total | 12 rows and -2,102.76 with correct reference | None |
| Standalone first page and rotated JPEG, test_alternate_images | Distinct IDs, 16 rows each, no final total | Distinct IDs, 16 rows each, null total and review warnings, rotation 270° | Rotated image first-pass GSTIN can confuse letters and digits |
| Mixed receiving packet, test_register_and_mixed | Digital cover and 14 handwritten rows, ambiguity flagged | 14 detected rows and review flags | Manual comparison found errors in quantities and names. Row count does not prove cell accuracy |
| Seven-page register, test_register_identifiers | Keep 173 tax lines, detect all IDs for one repeated name | 173 rows and 8 different GSTIN citations | Early parser split the second word of the name. Fixed and retested |
| Agreement question, test_cedar | 14-day exception and 30-day general rule | Both rules, pages 13 and 1, complete override reference | Fixed a line-break issue after inspecting the initial answer |
| Notice alone, test_cedar | No invented date | Explicitly reported absence of a deadline | None |
| Ask for CEO home address | Abstain | Not found in the indexed documents | Only a narrow negative test |
| Bill alone, test_meridian | Distinguish seller and manufacturer, no manufacturer's GSTIN | Separate legal names, explicit missing GSTIN | No cross-document inference before registration |
| Repeat the same question | Miss then hit | Second call hit in pytest and in Chrome | Cache is per process |
| Queue registration, repeat before and after Ready | Old context reused only before Ready | Hit while queued, miss after publication, two document sources | Index version changed as intended |
| Delete a Ready record in test transaction | Bypass cached result | Miss and no answer after deletion | Maintenance test only |
| Reupload identical bytes and then change bytes under same name | Reuse first ID and allocate a new ID for changed content | Both assertions passed, cross-workspace ID independent | No visual deduplication |
| Truncated PDF and retry, test_leases_limit_and_retry | Fail extraction, never searchable | Failed extraction, manual retry accepted only from Failed | Permanent damage cannot be fixed by retry |
| Simulated transient error, Chrome SMOKE_FILE | Automatic recovery without manual input | Saw temporary failure, then Inspect, 3 rows and successful JSON download | Requires demo switch |
| Expire a lease twice | New generation, stale writer rejected, bounded attempts | Lease reclaimed, old checkpoint rejected and final failure observed | Forced timestamps simulate expiry, not a physical host crash |
| Partial publication, test_rollback_partial_publish | Roll back all chunks, safe retry | Zero chunks after forced constraint error, one after successful retry | None |
| Separate firms and sessions, test_cross_session_search_while_other_firm_processes | Query Ready content while foreign upload is Processing | Correct three suppliers, no foreign seller, unrelated user could not read history | Processing state held during the test |
| Browser citation and client switch | Highlight on the original page, fresh chat | Chrome loaded page 13 with a nonzero highlight. Switching clients removed answer cards | Verified locally |
| PDF quota and duplicate at limit | Permit 50 distinct files, allow repeat, reject 51st | All assertions passed | Uses provisional PDF headers to test admission only |
