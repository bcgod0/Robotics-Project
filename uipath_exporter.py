"""
uipath_exporter.py
==================
UiPath ↔ Resume Analyzer bridge script.

This script is called by the UiPath bot (via "Run Python Script" or
"Invoke Python Method" activity) to append a new result row to the
queue CSV file that the UiPath workflow monitors.

It is also called directly by resume_analyzer.py after every successful
/api/analyze call (via append_result()).

Queue file: uipath_queue.csv  (same folder as this script)
Columns   : Timestamp | Candidate Name | Job Title | Company | Match Score (%)

Usage (from UiPath Python activity):
    script = UiPath.Python.PythonScript("path/to/uipath_exporter.py")
    script.InvokeMethod("append_result", candidate_name, job_title, company, score)
"""

import csv
import os
from datetime import datetime

# ── Config ──────────────────────────────────────────────────────────────────
_HERE = os.path.dirname(os.path.abspath(__file__))
QUEUE_CSV = os.path.join(_HERE, "uipath_queue.csv")

COLUMNS = ["Timestamp", "Candidate Name", "Job Title", "Company", "Match Score (%)"]


# ── Core function ─────────────────────────────────────────────────────────────
def append_result(candidate_name: str, job_title: str, company: str, match_score) -> str:
    """
    Append one analysis result row to uipath_queue.csv.

    Parameters
    ----------
    candidate_name : str   – Extracted from resume (profile['name'])
    job_title      : str   – Parsed job title   (job['title'])
    company        : str   – Parsed company name (job['company'])
    match_score    : int   – Match percentage 0-100

    Returns
    -------
    str – Absolute path of the CSV file written to.
    """
    file_exists = os.path.isfile(QUEUE_CSV)
    row = {
        "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "Candidate Name": str(candidate_name).strip() or "Unknown",
        "Job Title": str(job_title).strip() or "Unknown",
        "Company": str(company).strip() or "Unknown",
        "Match Score (%)": int(match_score) if str(match_score).isdigit() else match_score,
    }

    with open(QUEUE_CSV, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)

    print(f"[uipath_exporter] ✅ Logged → {row}")
    return QUEUE_CSV


def clear_queue() -> None:
    """Delete the queue CSV (call after UiPath has processed it)."""
    if os.path.isfile(QUEUE_CSV):
        os.remove(QUEUE_CSV)
        print(f"[uipath_exporter] 🗑️  Queue cleared: {QUEUE_CSV}")


def read_all_rows() -> list:
    """Return all rows in the queue as a list of dicts."""
    if not os.path.isfile(QUEUE_CSV):
        return []
    with open(QUEUE_CSV, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


# ── CLI self-test ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    # Quick smoke-test
    path = append_result("Rijul Sharma", "ML Engineer", "Google", 87)
    print(f"Queue file: {path}")
    print("All rows:", read_all_rows())

