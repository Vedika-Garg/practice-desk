# Repeatable evaluation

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

## Next improvement

Build a withheld set of handwritten cells with reviewed transcripts and measure field accuracy and abstention separately. Compare second-pass region OCR and vision against that set. Never accept a quantity because it makes the arithmetic balance. Add real crash and concurrent-upload load tests before production.
