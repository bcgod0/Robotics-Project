"""
excel_writer.py
===============
Reads uipath_queue.csv and appends results to Resume_Results.xlsx
using Windows COM (win32com) — the same engine Microsoft Excel uses.

This replicates exactly what the UiPath Excel Logger bot would do:
  Timestamp | Candidate Name | Job Title | Company | Match Score (%)

Run modes
─────────
  python excel_writer.py          → process queue once and exit
  python excel_writer.py --watch  → keep running, process whenever CSV appears
"""

import os
import csv
import sys
import time
import argparse
from datetime import datetime

# ── Paths ────────────────────────────────────────────────────────────────────
_HERE = os.path.dirname(os.path.abspath(__file__))
QUEUE_CSV   = os.path.join(_HERE, "uipath_queue.csv")
EXCEL_PATH  = os.path.join(_HERE, "Resume_Results.xlsx")
SHEET_NAME  = "Results"
HEADERS     = ["Timestamp", "Candidate Name", "Job Title", "Company", "Match Score (%)"]

# Column widths (characters) for auto-formatting
COL_WIDTHS  = [22, 25, 30, 25, 18]


# ── Helpers ──────────────────────────────────────────────────────────────────
def _col_letter(n: int) -> str:
    """Convert 1-based column index to Excel letter (1→A, 26→Z, 27→AA …)."""
    result = ""
    while n:
        n, r = divmod(n - 1, 26)
        result = chr(65 + r) + result
    return result


def _read_queue() -> list[dict]:
    """Return rows from uipath_queue.csv (empty list if file missing)."""
    if not os.path.isfile(QUEUE_CSV):
        return []
    with open(QUEUE_CSV, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _clear_queue():
    """Delete the queue CSV after processing."""
    if os.path.isfile(QUEUE_CSV):
        os.remove(QUEUE_CSV)
        print(f"[excel_writer] 🗑️  Queue cleared.")


# ── Core: write to Excel via COM ─────────────────────────────────────────────
def process_queue(rows: list[dict]) -> int:
    """
    Append `rows` to Resume_Results.xlsx.
    Creates the file and header row on first run.
    Returns number of rows written.
    """
    import win32com.client as win32

    xl = win32.Dispatch("Excel.Application")
    xl.Visible = False
    xl.DisplayAlerts = False

    try:
        # ── Open or create workbook ──────────────────────────────────────────
        if os.path.isfile(EXCEL_PATH):
            wb = xl.Workbooks.Open(EXCEL_PATH)
        else:
            wb = xl.Workbooks.Add()

        # ── Get or create the Results sheet ──────────────────────────────────
        sheet = None
        for sh in wb.Sheets:
            if sh.Name == SHEET_NAME:
                sheet = sh
                break

        if sheet is None:
            sheet = wb.Sheets.Add()
            sheet.Name = SHEET_NAME

        # ── Ensure header row ────────────────────────────────────────────────
        # Check if A1 is already filled with our header
        if str(sheet.Cells(1, 1).Value or "").strip() != "Timestamp":
            for col_idx, header in enumerate(HEADERS, start=1):
                cell = sheet.Cells(1, col_idx)
                cell.Value = header
                # Bold + background colour for headers
                cell.Font.Bold = True
                cell.Interior.Color = 0x4472C4   # blue (BGR)
                cell.Font.Color = 0xFFFFFF        # white text
                cell.ColumnWidth = COL_WIDTHS[col_idx - 1]

        # ── Find next empty row ──────────────────────────────────────────────
        used = sheet.UsedRange
        next_row = used.Rows.Count + 1  # 1-based; header is row 1

        # ── Write each result row ────────────────────────────────────────────
        written = 0
        for row in rows:
            sheet.Cells(next_row, 1).Value = row.get("Timestamp", "")
            sheet.Cells(next_row, 2).Value = row.get("Candidate Name", "")
            sheet.Cells(next_row, 3).Value = row.get("Job Title", "")
            sheet.Cells(next_row, 4).Value = row.get("Company", "")

            # Score: store as number so Excel can chart/sort it
            score_raw = row.get("Match Score (%)", "0")
            try:
                sheet.Cells(next_row, 5).Value = int(score_raw)
            except (ValueError, TypeError):
                sheet.Cells(next_row, 5).Value = score_raw

            # Alternate row shading for readability
            if next_row % 2 == 0:
                for c in range(1, 6):
                    sheet.Cells(next_row, c).Interior.Color = 0xDDEBF7  # light blue

            next_row += 1
            written += 1

        # ── Auto-fit all columns ──────────────────────────────────────────────
        sheet.UsedRange.EntireColumn.AutoFit()

        # ── Save ──────────────────────────────────────────────────────────────
        if os.path.isfile(EXCEL_PATH):
            wb.Save()
        else:
            wb.SaveAs(EXCEL_PATH)

        print(f"[excel_writer] ✅ Saved {written} row(s) → {EXCEL_PATH}")
        return written

    finally:
        wb.Close(SaveChanges=False)
        xl.Quit()


# ── Run once ─────────────────────────────────────────────────────────────────
def run_once() -> int:
    rows = _read_queue()
    if not rows:
        print("[excel_writer] ℹ️  No pending results in queue. Nothing to write.")
        return 0
    n = process_queue(rows)
    _clear_queue()
    return n


# ── Watch mode ───────────────────────────────────────────────────────────────
def run_watch(poll_seconds: int = 10):
    print(f"[excel_writer] 👁️  Watching for {QUEUE_CSV} every {poll_seconds}s … (Ctrl+C to stop)")
    try:
        while True:
            if os.path.isfile(QUEUE_CSV):
                rows = _read_queue()
                if rows:
                    ts = datetime.now().strftime("%H:%M:%S")
                    print(f"[excel_writer] [{ts}] Found {len(rows)} new result(s)!")
                    process_queue(rows)
                    _clear_queue()
            time.sleep(poll_seconds)
    except KeyboardInterrupt:
        print("\n[excel_writer] Stopped.")


# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Resume Analyzer → Excel writer")
    parser.add_argument("--watch", action="store_true",
                        help="Keep running and process queue whenever it appears")
    parser.add_argument("--poll", type=int, default=10,
                        help="Polling interval in seconds (watch mode only, default 10)")
    args = parser.parse_args()

    if args.watch:
        run_watch(args.poll)
    else:
        sys.exit(0 if run_once() >= 0 else 1)

