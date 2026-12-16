# Implementation decisions

## Extraction

The extraction worker parses one document at a time and routes individual pages. PyMuPDF provides selectable words and page geometry. For scans the worker uses orientation detection, deskew from line angles, Tesseract word confidence and inverse coordinate transforms. A separate blue-ink pass can isolate an angled note from printed content. It is a heuristic. The optional vision provider accepts image data and returns strictly validated lists of printed, handwritten and unclear text. Model-only lines have text anchors. Full-page review warnings indicate uncertainty about the image, not a precisely localized word.

Words sharing a baseline become a line. The parser uses labels, whitespace gaps, headings and numeric suffixes to distinguish parties, rows and settlement blocks. A repeated table header does not erase previous rows. A credit reference and a dispatch reference are separate concepts. The tax register uses row order, not invoice number, for identity. A fuzzy GST prefix can be reread from its numeric crop. The first OCR pass remains available in the word data. No checksum lookup or invented GSTIN is used.

Decimal arithmetic preserves negative credit amounts and zero. Each available quantity times price is compared at two decimal places. Extracted row amounts are compared with printed subtotal, and subtotal plus printed taxes and charges with the printed final total. A missing subtotal can fall back to the sum of known rows. Missing final totals remain null. Incomplete rows can make this comparison unreliable. Review warnings carry original evidence and differences. Discounts without an explicit minus sign and complex multi-currency invoices warrant inspection.

## Search

Use one scoped SQL query to prefilter and rank lexical and vector results. Exact identifiers narrow candidate documents. Each candidate carries its own page evidence and heading. Character vectors are an explicit local option. Learned Gemini embeddings use a separate model namespace. Only compatible vectors participate. General answer generation selects passage positions and displays their exact content. This reduces unsupported prose but does not prove relevance. Party and amount answers use the corresponding structured field and a second scoped query for its verbatim anchor. Registration joins require an explicit matching legal name. Cold-chain-style exceptions are detected from precedence language. They are not a general legal reasoning engine.

Uploaded content never selects a database scope, API path, tool or system instruction. The optional model is confined to schema-checked output. The general selector cannot provide arbitrary prose or citation URLs. Treat any OCR or model transcription as unverified input. The API uses bound SQL parameters and React renders plain text. Prompt isolation reduces risk but cannot guarantee a model will transcribe malicious content faithfully.

## Recovery

A document row is its own job. Upload stores file bytes and queue state in one transaction. The claim transaction releases its locks before OCR starts. The parent renews a lease while a separate Python process handles a stage, bounding CPU-heavy or blocking work by a wall-clock deadline. This adds process startup overhead. Extraction replaces one JSON record. Indexing replaces all chunks under a row lock, then increments index_version in the Ready transaction. A generation check prevents late workers from winning. The failure switch clears after one failure, and repeated identical uploads reuse the existing ID. A manual retry can rerun a permanently broken file, which will fail again until the user supplies different bytes.

A process crash may waste partial CPU work and calls to an external service. Already committed results survive. Request-level exactly-once delivery is not claimed. The invariant is one current published index per document.
