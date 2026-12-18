"""One extraction per process so native OCR allocations die with the stage."""

import json
import sys
from contextlib import redirect_stdout

from .extract import InvalidFile, extract

if __name__ == "__main__":
    with redirect_stdout(sys.stderr):
        try:
            result = extract(sys.stdin.buffer.read(), sys.argv[1], sys.argv[2])
        except InvalidFile as exc:
            result = {"invalid": str(exc)}
    sys.stdout.buffer.write(json.dumps(result).encode("utf8"))
