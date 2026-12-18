# Reviewer walkthrough

On Render use the private reviewer logins. For local testing use a fresh seed from README. Use synthetic examples only. Keep the private credentials outside this repository. If the four fixture folders are already indexed, use a new workspace for demonstrations requiring a fresh upload. Use two browser profiles or a normal and private window so cookies remain separate.

## 1. Extraction and review

1. Sign in as owner. Select Firm A and the first seeded transit workspace. Upload the selectable invoice and scanned PNG from the recovery folder.
2. Watch Queued and Processing advance to Ready. Open Inspect → Rows. Check quantity, unit price and amount. Select a row to see its highlighted source.
3. Open Fields, then Review. Explain why the handling charge belongs in the total. On the scan compare the printed and computed values. Click the warning to open the source.
4. Inspect the two-page scanned invoice. Switch pages, open Transcript and check the handwritten note. Export JSON and inspect the field paths. Open the mixed packet in the fulfilment workspace to show the review flag on the unclear mark.

## 2. Buried clause and abstention

1. Choose the fulfilment workspace. In search scope choose only the service agreement. Ask “What is the claim deadline for a delayed temperature-controlled shipment?”.
2. Open the exception citation and check the highlighted operative clause. Return to the general rule citation and explain the precedence language.
3. Change scope to the service notice and repeat. Check that the notice does not supply the deadline. Select all ready documents and ask whether the notice supplies a different deadline.
4. Ask “What is the CEO home address?”. Expect the explicit no-answer response.

## 3. Processing, deduplication and recovery

1. Start in a workspace with a Ready invoice. Ask for its total and keep the answer visible.
2. Locally with DEMO_FAILURE=1, select Simulate one temporary failure and upload a new scan. On Render the switch is hidden. Upload normally and use the local test report for retry evidence. Ask the original question while the new file waits. In the local demo observe the temporary failure and automatic retry. The switch applies only to new content.
3. When the file becomes Ready, select it as the search scope. Ask for its printed total. Upload the same bytes again and verify Already uploaded, one document ID and no extra result.
4. Upload the damaged PDF and a valid new file. The damaged PDF fails extraction. Retry demonstrates that permanent damage remains permanent. Verify the valid file can progress independently.

## 4. Repeatability and cache freshness

1. Open EVALUATION.md and run the full suite using README. Select a fresh workspace and upload just the distributor bill.
2. Ask “Who supplied our steel, who manufactured it, and what GSTIN belongs to the manufacturer?”. Observe missing registration evidence. Repeat the exact question for a cache hit.
3. Upload the registration scan in that workspace. Wait for Ready, then repeat without changing the document filter. The index version changes and the first new query misses. Open both sources. Repeat for a new hit.
4. Select bill-only scope and verify the registration identifier is unavailable again. Show the known handwriting limitation.

## 5. Isolation under load

1. In profile one, sign in as owner and ask “Who supplied our steel?” in the venue workspace. Copy a document page URL from the browser image's context menu.
2. In profile two sign in as accountant. Ask the same question in the transit workspace. Compare sellers and open each bill. The venue workspace is absent. Open the copied venue URL in this second session and verify 404.
3. Sign out of profile two and sign in as the independent owner. Open the same URL and verify 404. Start a new upload in the independent workspace with the transient switch on only if enabled locally.
4. While that file is processing, query the Ready venue bill in profile one. Confirm that the independent file never appears there. Finally sign in as the client user and verify only one workspace, upload and chat access, and no management controls.
