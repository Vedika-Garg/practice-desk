"""Generate the strict review table from a completed strict_run.py capture."""

import json
import re
import sys
from collections import Counter
from decimal import Decimal as D
from pathlib import Path


def evaluate(data):
    checks = []

    def check(label, expected, observed, ok):
        checks.append((label, expected, str(observed), "PASS" if ok else "FAIL"))

    docs = data["fixtures"]

    def doc(prefix):
        return next(v for k, v in docs.items() if k.startswith(prefix))

    def output(prefix):
        return doc(prefix)["output"]

    def notes(o):
        return [
            " ".join(l["text"] for l in p["lines"] if l["method"] == "handwritten")
            for p in o["pages"]
        ]

    def warning(o, code):
        return any(w["code"] == code for w in o["warnings"])

    def inv(prefix):
        o = output(prefix)
        return [
            o["invoice_number"],
            len(o["pages"]),
            len(o["line_items"]),
            o["subtotal"],
            o["tax"],
            o["total"],
        ]

    def compare(name, exp, obs):
        check(name, ", ".join(map(str, exp)), ", ".join(map(str, obs)), exp == obs)

    compare(
        "E1 Steel (ID, pages, rows, net, IGST, total, mismatch)",
        ["NST-441", 2, 30, "95260.00", "17146.80", "112406.80", False],
        inv("01_steel_tax") + [warning(output("01_steel_tax"), "mismatch")],
    )
    o = output("02_ti")
    note = "Recheck freight - hold for review"
    rec = o["reconciliation"]["total"]
    compare(
        "E2 Timber (printed, computed, difference, warning, OCR pages, note pages)",
        [
            "CT-205",
            2,
            24,
            "232036.00",
            "41766.48",
            "273877.48",
            "273802.48",
            "75.00",
            True,
            2,
            2,
        ],
        inv("02_ti")
        + [
            rec["calculated"],
            rec["difference"],
            warning(o, "mismatch"),
            sum(any(l["method"] == "ocr" for l in p["lines"]) for p in o["pages"]),
            sum(note in n for n in notes(o)),
        ],
    )
    for label, prefix, expected in [
        (
            "E3 Footwear",
            "03_sa",
            [
                "DS-119",
                1,
                14,
                "432575.02",
                "Dockstep Industrial Footwear",
                "Lockstep Footwear Works",
            ],
        ),
        (
            "E4 Distributor",
            "01_steel_d",
            [
                "RM-071",
                2,
                27,
                "102288.30",
                "Rivetlane Metals Distribution",
                "Arcbeam Rolling Works",
            ],
        ),
    ]:
        o = output(prefix)
        compare(
            label,
            expected,
            inv(prefix)[:3]
            + [o["total"], o["seller"]["name"], o["manufacturer"]["name"]],
        )
    o = output("02_cr")
    compare(
        "E5 Credit",
        ["credit_note", "CN-RM-071", "RM-071", 12, "-2102.76"],
        [
            o["document_type"],
            o["invoice_number"],
            o["referenced_document"],
            len(o["line_items"]),
            o["total"],
        ],
    )
    o = output("03_ma")
    compare(
        "E6 Registration",
        [
            "Arcbeam Rolling Works",
            "05DEMOX0105A1ZX",
            "Manufacturer copy - not the seller",
        ],
        [o["gst_registrant"]["name"], o["gst_registrant"]["gstin"], notes(o)[0]],
    )
    o = output("04_")
    rows = o["register_rows"]
    compare(
        "E7 Register",
        [
            7,
            173,
            dict(B2B=119, AMEND=20, CREDIT=21, B2C=13),
            "636798.00",
            "114623.64",
            "751421.64",
        ],
        [len(o["pages"]), len(rows), dict(Counter(r["section"] for r in rows))]
        + [
            str(sum(D(r[k].replace(",", "")) for r in rows))
            for k in ("taxable", "tax", "gross")
        ],
    )
    o = output("01_cold")
    compare(
        "E8 Notice (table sizes incl headers, deadline, p2 note)",
        [[(15, 5), (17, 5)], None, "Logger export missing - ask depot"],
        [
            [
                (
                    len(t["rows"]),
                    min(sum(bool(cell) for cell in row) for row in t["rows"]),
                )
                for p in o["pages"]
                for t in p.get("tables", [])
            ],
            o.get("deadline"),
            notes(o)[1],
        ],
    )
    o = output("02_v")
    compare(
        "E9 Agreement pages, full sections",
        [24, 24],
        [
            len(o["pages"]),
            sum(
                len(p["transcription"]) > 500
                and bool(re.search(rf"(?m)^0?{i}\. \S", p["transcription"]))
                for i, p in enumerate(o["pages"], 1)
            ),
        ],
    )
    o = output("03_mi")
    rows = o["register_rows"]
    qty = [16, 12, 47, 29, 8, 4, 21, 32, 9, 18, 13, 48, 17, 22]
    remarks = "Seal good|Hold 2 for check|3 damp|Count again|Logged 09:52|1 file missing|Carton 3|No damage|Do not invoice yet|Tag mix-up|One spare|See sheet B|Box wet|One torn".split(
        "|"
    )
    descriptions = "Pallets cold room A|Pallets cold room B|Thermal sleeves|Blue insulated tubs|Sealed sample cartons|Temperature loggers|Green seals|Reusable black crates|Dry ice boxes|Return totes|Cargo straps|Foam inserts|Dock markers|Pallet wrap rolls".split(
        "|"
    )
    correct = sum(
        r.get("description") == descriptions[i]
        and r.get("quantity") == q
        and r.get("remarks") == m
        and r.get("decision")
        == ("count check" if i == 3 else "review" if i in (5, 8, 13) else "accepted")
        and r["evidence"]["method"] == "handwritten"
        for i, (r, q, m) in enumerate(zip(rows, qty, remarks))
    )
    compare(
        "E10 Mixed (methods, rows, exact full rows, note, strike review)",
        [True, True, 14, 14, True, True],
        [
            *[
                any(l["method"] == method for l in p["lines"])
                for p, method in zip(o["pages"], ["pdf", "ocr"])
            ],
            len(rows),
            correct,
            "Cross-check logger before closing case. No deadline noted here."
            in notes(o)[1],
            any(
                w["code"] == "needs_review" and "struck-out" in w["evidence"]["anchor"]
                for w in o["warnings"]
            ),
        ],
    )

    def amounts(o):
        return str(sum(D(r["amount"]) for r in o["line_items"]))

    o = output("01_text")
    compare(
        "E11 Handling",
        ["JT-2026-014", "11590.00", "300.00", "11890.00", False],
        [
            o["invoice_number"],
            amounts(o),
            o["other_charges"],
            o["total"],
            warning(o, "mismatch"),
        ],
    )
    o = output("03_sc")
    compare(
        "E12 Scan (difference, mismatch, ink, localized review)",
        [
            "QP-2026-031",
            3,
            "3240.00",
            "3250.00",
            "10.00",
            True,
            "Recheck freight",
            True,
        ],
        [
            o["invoice_number"],
            len(o["line_items"]),
            amounts(o),
            o["total"],
            o["reconciliation"]["total"]["difference"],
            warning(o, "mismatch"),
            notes(o)[0],
            any(
                w["code"] == "needs_review"
                and w["evidence"]["anchor"] == "Ambiguous ink mark"
                and w["evidence"]["bbox"][0] > 0.4
                for w in o["warnings"]
            ),
        ],
    )
    o = output("timber_invoice_handwritten_rot")
    compare(
        "E13 Rotated (ID, pages, degrees, page subtotal, total, warning)",
        ["CT-205", 1, 270, "139876.00", None, True],
        [
            o["invoice_number"],
            len(o["pages"]),
            o["pages"][0]["rotation"],
            o["pages"][0].get("page_subtotal"),
            o["total"],
            warning(o, "missing_total"),
        ],
    )
    o = doc("corrupted")
    compare(
        "E14 Damaged (size, status, stage, message, other jobs)",
        [59, "Failed", "extraction", "Truncated PDF: end marker missing", True],
        [
            o["size"],
            o["status"],
            o["failed_stage"],
            o["error"],
            all(d["status"] == "Ready" for d in docs.values() if d != o),
        ],
    )
    return checks


def report(data):
    checks = evaluate(data)
    for i, (q, result) in enumerate(data["answers"].items(), 1):
        a = result["answer"]
        refs = result["citations"]

        def cited(prefix, part="", page=None):
            return any(
                r["filename"].startswith(prefix)
                and part in r["passage"]
                and (page is None or page == r["page"])
                for r in refs
            )

        if i in (3, 4, 9):
            expected = "Not found in the indexed documents"
            ok = a == expected and not refs
        if i == 1:
            names = [
                "Northforge Steelworks",
                "Cedarline Timber Company",
                "Dockstep Industrial Footwear",
            ]
            expected = ", ".join(names)
            ok = (
                all(
                    n in a and cited(p, n)
                    for n, p in zip(names, ["01_steel_tax", "02_ti", "03_sa"])
                )
                and "Lockstep" not in a
            )
        if i == 2:
            expected = "05DEMOX0205T1ZX"
            ok = expected in a and cited("02_ti", expected)
        if i == 5:
            expected = (
                "Rivetlane supplies, Arcbeam manufactures, registration 05DEMOX0105A1ZX"
            )
            ok = (
                all(n in a for n in ("Rivetlane", "Arcbeam", "05DEMOX0105A1ZX"))
                and "05DEMOX0071R1ZX" not in a
                and cited("01_steel_d", "Rivetlane")
                and cited("01_steel_d", "Arcbeam")
                and cited("03_ma", "05DEMOX0105A1ZX")
            )
        if i == 6:
            expected = (
                "Multiple cited IDs including 05DEMOX0830D1ZX and 05DEMOX0837D1ZX"
            )
            ok = all(
                n in a and cited("04_", n)
                for n in ["05DEMOX0830D1ZX", "05DEMOX0837D1ZX"]
            )
        if i == 7:
            expected = "Schedule C p13, 14 calendar days after scheduled delivery overrides p1 (30 days)"
            ok = (
                all(
                    n in a
                    for n in (
                        "14 calendar days after the scheduled delivery date",
                        "overrides",
                        "30 calendar days",
                    )
                )
                and "20 business days" not in a
                and any("Schedule C" in r["heading"] for r in refs)
                and cited("02_v", "14 calendar", 13)
                and cited("02_v", "30 calendar", 1)
            )
        if i == 8:
            expected = "No deadline in notice, agreement governs, cite both"
            ok = (
                "notice does not" in a
                and cited("01_cold", "deadline")
                and cited("01_cold", "signed service agreement")
                and cited("02_v", "14 calendar", 13)
            )
        summary = a
        if i in (7, 8):
            summary = " / ".join(
                s.split(". ")[0]
                if s.startswith("The notice")
                else ". ".join(s.split(". ")[:2])
                for s in a.splitlines()
            )
        summary += (
            " ("
            + ", ".join(
                dict.fromkeys(
                    r["filename"].split("_")[1] + " p" + str(r["page"]) for r in refs
                )
            )
            + ")"
            if refs
            else " (no citations)"
        )
        checks.append((f"Q{i} {q}", expected, summary, "PASS" if ok else "FAIL"))
    cases = [
        ("Repeat bytes", "One document and one hit"),
        ("Reuse filename", "Two documents"),
        ("Concurrent upload", "Only old source during processing, then both"),
        ("Transient error", "Retry to Ready, clean counts"),
        ("Kill during extraction", "Reclaim, Ready, clean counts"),
        ("Kill after insert", "Invisible before commit, recover once"),
        ("Cache", "Miss, hit, miss with added evidence"),
        ("Unassigned accountant", "All scoped routes deny"),
        ("Other firm", "All scoped routes deny"),
        ("Sibling client", "Read and upload denied"),
        ("20 scans ahead", "B can query and finish before A drains"),
        ("Signup", "No existing firm or data"),
        (
            "Unseen layout",
            "UQ-81276, Meadow Supply Ltd, 2026-11-07, USD, 22 + 1.25 = 23.25, two rows",
        ),
    ]
    for i, (name, expected) in enumerate(cases, 1):
        ok, obs = data["reliability"][str(i)]
        checks.append((f"R{i} {name}", expected, obs, "PASS" if ok else "FAIL"))
    assert len(checks) == 36
    return checks


if __name__ == "__main__":
    results = report(json.loads(Path(sys.argv[1]).read_text(encoding="utf8")))
    print("| Check | Expected | Observed | Pass/fail |\n|---|---|---|---|")
    for row in results:
        print(
            "| "
            + " | ".join(str(v).replace("\n", " / ").replace("|", "\\|") for v in row)
            + " |"
        )
    sys.exit(int(any(r[-1] == "FAIL" for r in results)))
