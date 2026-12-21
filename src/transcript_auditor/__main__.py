"""Module entrypoint for `python3 -m transcript_auditor`."""
from __future__ import annotations

from transcript_auditor.auditor import main

if __name__ == "__main__":
    raise SystemExit(main())
