"""Download the two FRED series into data/raw/ and record their SHA-256 checksums.

    python analysis/get_data.py

The raw files are copyrighted by Coinbase and Nasdaq, Inc. and are not part of this
repository. FRED appends new days and may revise the latest ones, so data/CHECKSUMS.txt
records the SHA-256 of the rows the study uses (1 February 2015 to 24 December 2026 for NDX and 25 December 2026 for BTC),
and the script reports whether a fresh download contains exactly those rows.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from spillover.data import SERIES, download, window_sha256  # noqa: E402


def main() -> None:
    raw = ROOT / "data" / "raw"
    download(raw)
    ref = {}
    ref_file = ROOT / "data" / "CHECKSUMS.txt"
    if ref_file.exists():
        for line in ref_file.read_text().splitlines():
            if line and not line.startswith("#"):
                h, name = line.split()
                ref[name] = h
    for code in SERIES.values():
        name = f"{code}.csv"
        h = window_sha256(raw / name)
        status = "same rows as the paper" if ref.get(name) == h else "DIFFERENT rows from the paper"
        print(f"{name}  sample rows {h[:16]}...  ({status})")


if __name__ == "__main__":
    main()
