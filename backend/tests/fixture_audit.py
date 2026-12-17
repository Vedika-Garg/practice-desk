"""Scan application and configuration files for constants copied from QA data."""

import json
import re
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

root = Path(__file__).resolve().parents[2]
data = json.loads(Path(sys.argv[1]).read_text(encoding="utf8"))
values = set(data["fixtures"]) | set(data["answers"])
values.update(
    "Juniper Meridian Cedarline Northforge Lockstep Dockstep Arcbeam Rivetlane Mallowleaf Bluefen Quartz Meadow".split()
)
values.update(
    ["751421.64", "636798.00", "114623.64", "139876.00", "273802.48", "UQ-81276"]
)
for doc in data["fixtures"].values():
    o = doc.get("output", {})
    values.update(re.findall(r"\b[0-9]{2}[A-Z0-9]{13}\b", json.dumps(o)))
    for k in (
        "invoice_number",
        "vendor",
        "referenced_document",
        "subtotal",
        "total",
        "tax",
    ):
        if o.get(k):
            values.add(o[k])
    for k in ("seller", "manufacturer", "gst_registrant", "bill_to", "consignee"):
        if o.get(k, {}).get("name"):
            values.add(o[k]["name"])
    for row in o.get("register_rows", []):
        if row.get("party"):
            values.add(row["party"])
for v in list(values):
    if re.fullmatch(r"-?\d+\.\d+", v):
        values.update([f"{Decimal(v):,.2f}", v.removesuffix(".00"), v.replace(".", "")])
files = subprocess.check_output(
    [sys.argv[2], "ls-files", "-co", "--exclude-standard"], cwd=root, text=True
).splitlines()
hits = []
checked = 0
for f in files:
    path = root / f
    if (
        "tests" in path.parts
        or path.suffix == ".md"
        or path.name in ("package-lock.json", "smoke.mjs")
    ):
        continue
    checked += 1
    text = path.read_text(encoding="utf8").casefold()
    for v in values:
        if v.casefold() in text:
            hits.append((f, v))
print(checked, "files", len(values), "patterns", hits)
sys.exit(bool(hits))
