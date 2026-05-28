"""
ETL Script 01 — Extract Raw Data
=================================
Reads all 7 source xlsx files from data/raw/n100/ and saves each as a
clean CSV to data/raw/. Handles the header-on-row-2 pattern (row 0 is
a title string, row 1 is column headers). Prints shape and sample for
each table.

Usage:
    python etl/01_extract_raw.py
"""

import os
import sys
import pandas as pd
from pathlib import Path

# ── Paths ────────────────────────────────────────────────────────────────────
ROOT       = Path(__file__).resolve().parent.parent
RAW_XLSX   = ROOT / "data" / "raw" / "n100"
RAW_CSV    = ROOT / "data" / "raw"
RAW_CSV.mkdir(parents=True, exist_ok=True)

# ── Table configs ─────────────────────────────────────────────────────────────
# Each entry: (xlsx_filename_stem, sheet_name_or_None, header_row_index)
# All source sheets have a title row at index 0, real headers at index 1.
TABLES = [
    ("companies",     "Companies",   1),
    ("analysis",      "Analysis",    1),
    ("balancesheet",  "Balance Sheet", 1),
    ("profitandloss", "Profit & Loss", 1),
    ("cashflow",      "Cash Flow",   1),
    ("prosandcons",   "Pros & Cons", 1),
    ("documents",     "Documents",   1),
]

def extract_table(stem: str, sheet: str, header_row: int) -> pd.DataFrame:
    path = RAW_XLSX / f"{stem}.xlsx"
    if not path.exists():
        raise FileNotFoundError(f"Source file not found: {path}")

    df = pd.read_excel(path, sheet_name=sheet, header=header_row, dtype=str)

    # Strip whitespace from all string cells
    df = df.apply(lambda col: col.str.strip() if col.dtype == object else col)

    # Drop fully-empty rows
    df.dropna(how="all", inplace=True)

    return df


def main():
    print("=" * 60)
    print("ETL 01 — Extract Raw XLSX → CSV")
    print("=" * 60)

    summary = []

    for stem, sheet, header_row in TABLES:
        print(f"\n[{stem}]")
        try:
            df = extract_table(stem, sheet, header_row)
            out_path = RAW_CSV / f"{stem}.csv"
            df.to_csv(out_path, index=False, encoding="utf-8-sig")

            print(f"  ✓ Rows   : {len(df):,}")
            print(f"  ✓ Columns: {list(df.columns)}")
            print(f"  ✓ Saved  : {out_path.relative_to(ROOT)}")
            summary.append((stem, len(df), "OK"))

        except Exception as e:
            print(f"  ✗ ERROR  : {e}", file=sys.stderr)
            summary.append((stem, 0, str(e)))

    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(f"{'Table':<20} {'Rows':>8}  {'Status'}")
    print("-" * 60)
    for name, rows, status in summary:
        print(f"{name:<20} {rows:>8,}  {status}")

    errors = [s for s in summary if s[2] != "OK"]
    if errors:
        print(f"\n⚠  {len(errors)} table(s) failed. Fix before running ETL 02.")
        sys.exit(1)
    else:
        print(f"\n✅ All {len(summary)} tables extracted successfully.")


if __name__ == "__main__":
    main()
