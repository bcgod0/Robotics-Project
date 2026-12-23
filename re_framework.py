"""
re_framework.py — Unit 5: Advanced Automation, Debugging & RE Framework
========================================================================
Implements the exact UiPath Robotic Enterprise Framework (RE Framework)
State Machine architecture for queue-based enterprise processing:

    ┌─────────────────────────────────────────────────────────────┐
    │                          INIT                               │
    │   Load config, validate queue/Excel, initialize logger      │
    └──────────────────────────┬──────────────────────────────────┘
                               ▼
    ┌─────────────────────────────────────────────────────────────┐
    │                 GET TRANSACTION DATA                        │
    │   Fetch next pending row from uipath_queue.csv              │
    └──────────────┬──────────────────────────────────┬───────────┘
                   │ Item Found                       │ No More Data
                   ▼                                  ▼
    ┌──────────────────────────────┐     ┌────────────────────────┐
    │     PROCESS TRANSACTION      │     │      END PROCESS       │
    │  Validate business rules     │     │  Flush Excel report,   │
    │  SystemException → Retry     │     │  write summary & clean │
    │  BusinessRuleException→Skip  │     │  up queue              │
    └──────────────────────────────┘     └────────────────────────┘
"""

import csv
import os
import traceback
from datetime import datetime
from typing import Any, Dict, List, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
QUEUE_CSV = os.path.join(_HERE, "uipath_queue.csv")
EXCEL_PATH = os.path.join(_HERE, "Resume_Results.xlsx")
LOG_DIR = os.path.join(_HERE, "logs")
LOG_FILE = os.path.join(LOG_DIR, "re_framework.log")

HEADERS = ["Timestamp", "Candidate Name", "Job Title", "Company", "Match Score (%)"]


# ── Custom Exceptions (System vs Business — Unit 5) ──────────────────────────
class BusinessRuleException(Exception):
    """Non-retryable exception: invalid input data (e.g., empty name or out-of-range score)."""


class SystemException(Exception):
    """Retryable infrastructure/application exception (e.g., transient file lock)."""


# ── Structured Logger ────────────────────────────────────────────────────────
class FrameworkLogger:
    def __init__(self, log_path: str = LOG_FILE):
        self.log_path = log_path
        self.entries: List[Dict[str, str]] = []
        try:
            os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
        except OSError:
            import tempfile
            self.log_path = os.path.join(tempfile.gettempdir(), "re_framework.log")

    def log(self, level: str, state: str, message: str) -> None:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        entry = {"timestamp": ts, "level": level, "state": state, "message": message}
        self.entries.append(entry)
        line = f"[{ts}] [{level:<5}] [{state:<20}] {message}\n"
        try:
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(line)
        except Exception:
            pass
        print(line.strip())


# ── Queue Helpers ────────────────────────────────────────────────────────────
def read_queue_items(csv_path: str = QUEUE_CSV) -> List[Dict[str, Any]]:
    if not os.path.isfile(csv_path):
        return []
    with open(csv_path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def get_recent_logs(limit: int = 80) -> List[str]:
    if not os.path.isfile(LOG_FILE):
        return []
    with open(LOG_FILE, "r", encoding="utf-8") as f:
        lines = [ln.rstrip("\n") for ln in f.readlines()]
    return lines[-limit:]


# ── RE Framework State Machine ───────────────────────────────────────────────
class REFrameworkRunner:
    """
    Executes queued resume-matching transactions with:
      - 4-state lifecycle (Init → GetTransactionData → ProcessTransaction → EndProcess)
      - Business vs System exception separation
      - Configurable retry count for SystemExceptions
      - Switch-based score tier classification (Unit 3 Control Flow parallel)
      - Structured logging
    """

    def __init__(self, max_retry_number: int = 2, simulate_system_error: bool = False):
        self.config: Dict[str, Any] = {
            "MaxRetryNumber": max_retry_number,
            "QueuePath": QUEUE_CSV,
            "OutputExcelPath": EXCEL_PATH,
            "SheetName": "Results",
            "SimulateSystemError": simulate_system_error,
        }
        self.logger = FrameworkLogger()
        self.state: str = "INIT"
        self.transaction_number: int = 0
        self.queue: List[Dict[str, Any]] = []
        self.processed_rows: List[Dict[str, Any]] = []
        self.stats: Dict[str, int] = {
            "total": 0,
            "succeeded": 0,
            "business_exceptions": 0,
            "system_exceptions": 0,
            "retries_used": 0,
        }
        self.state_transitions: List[Dict[str, str]] = []
        self._simulated_once = False

    def _transition(self, new_state: str, reason: str) -> None:
        self.state_transitions.append({
            "timestamp": datetime.now().strftime("%H:%M:%S"),
            "from": self.state,
            "to": new_state,
            "reason": reason,
        })
        self.state = new_state

    def _classify_tier(self, score: int) -> str:
        """Control flow Switch equivalent: map match % to recruiting tier."""
        if score >= 80:
            return "Tier A (Strong Match)"
        if score >= 60:
            return "Tier B (Moderate Match)"
        return "Tier C (Skill Gap)"

    # ── State 1: INIT ────────────────────────────────────────────────────────
    def state_init(self) -> None:
        self.logger.log("INFO", "INIT", "Initializing RE Framework configuration and resources...")
        self.queue = read_queue_items(self.config["QueuePath"])
        self.stats["total"] = len(self.queue)
        self.logger.log(
            "INFO",
            "INIT",
            f"Loaded config (MaxRetryNumber={self.config['MaxRetryNumber']}). "
            f"Pending queue items: {len(self.queue)}.",
        )
        self._transition("GET_TRANSACTION_DATA", "Initialization succeeded")

    # ── State 2: GET TRANSACTION DATA ────────────────────────────────────────
    def state_get_transaction_data(self) -> Optional[Dict[str, Any]]:
        if self.transaction_number >= len(self.queue):
            self.logger.log("INFO", "GET_TRANSACTION_DATA", "No more transaction items in queue.")
            self._transition("END_PROCESS", "Queue exhausted")
            return None
        item = self.queue[self.transaction_number]
        self.transaction_number += 1
        self.logger.log(
            "INFO",
            "GET_TRANSACTION_DATA",
            f"Fetched Transaction #{self.transaction_number}: "
            f"{item.get('Candidate Name', 'Unknown')} → {item.get('Job Title', 'Unknown')}",
        )
        self._transition("PROCESS_TRANSACTION", f"Processing item #{self.transaction_number}")
        return item

    # ── State 3: PROCESS TRANSACTION ─────────────────────────────────────────
    def state_process_transaction(self, item: Dict[str, Any]) -> None:
        retry = 0
        max_retries = self.config["MaxRetryNumber"]

        while True:
            try:
                # Simulated transient SystemException for Unit 5 demo
                if self.config["SimulateSystemError"] and not self._simulated_once:
                    self._simulated_once = True
                    raise SystemException("Simulated transient Excel COM lock (HTTP 503 / File Busy).")

                candidate = str(item.get("Candidate Name", "")).strip()
                job_title = str(item.get("Job Title", "")).strip()
                company = str(item.get("Company", "")).strip() or "Unknown"
                raw_score = item.get("Match Score (%)", "")

                # Business Rule Validation
                if not candidate or not job_title:
                    raise BusinessRuleException("Missing required Candidate Name or Job Title.")
                try:
                    score = int(float(raw_score))
                except (TypeError, ValueError):
                    raise BusinessRuleException(f"Invalid Match Score value: '{raw_score}'.")
                if score < 0 or score > 100:
                    raise BusinessRuleException(f"Match Score out of bounds (0-100): {score}.")

                tier = self._classify_tier(score)
                enriched = {
                    "Timestamp": item.get("Timestamp") or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "Candidate Name": candidate,
                    "Job Title": job_title,
                    "Company": company,
                    "Match Score (%)": score,
                    "Tier": tier,
                }
                self.processed_rows.append(enriched)
                self.stats["succeeded"] += 1
                self.logger.log(
                    "INFO",
                    "PROCESS_TRANSACTION",
                    f"Transaction #{self.transaction_number} SUCCEEDED → {candidate} | {job_title} | {score}% | {tier}",
                )
                break

            except BusinessRuleException as bre:
                self.stats["business_exceptions"] += 1
                self.logger.log(
                    "WARN",
                    "PROCESS_TRANSACTION",
                    f"BusinessRuleException (NO RETRY) on #{self.transaction_number}: {bre}",
                )
                break

            except SystemException as se:
                retry += 1
                self.stats["retries_used"] += 1
                if retry <= max_retries:
                    self.logger.log(
                        "ERROR",
                        "PROCESS_TRANSACTION",
                        f"SystemException on #{self.transaction_number} (Retry {retry}/{max_retries}): {se}",
                    )
                    continue
                self.stats["system_exceptions"] += 1
                self.logger.log(
                    "ERROR",
                    "PROCESS_TRANSACTION",
                    f"SystemException on #{self.transaction_number} EXHAUSTED retries: {se}",
                )
                break

            except Exception as exc:
                self.stats["system_exceptions"] += 1
                self.logger.log(
                    "ERROR",
                    "PROCESS_TRANSACTION",
                    f"Unhandled exception: {exc}\n{traceback.format_exc()}",
                )
                break

        self._transition("GET_TRANSACTION_DATA", f"Finished item #{self.transaction_number}")

    # ── State 4: END PROCESS ─────────────────────────────────────────────────
    def state_end_process(self, flush_excel: bool = True, clear_queue_on_success: bool = False) -> Dict[str, Any]:
        excel_status = "skipped (no valid rows)"
        if flush_excel and self.processed_rows:
            try:
                from excel_writer import process_queue as _com_write
                written = _com_write(self.processed_rows)
                excel_status = f"flushed {written} row(s) via Excel COM"
            except Exception as exc:
                excel_status = f"COM write skipped ({exc}); rows preserved in memory/log"

        if clear_queue_on_success and self.processed_rows and os.path.isfile(self.config["QueuePath"]):
            try:
                os.remove(self.config["QueuePath"])
                self.logger.log("INFO", "END_PROCESS", "Cleared processed queue CSV.")
            except Exception:
                pass

        self.logger.log(
            "INFO",
            "END_PROCESS",
            f"RE Framework finished. Stats={self.stats} | Excel={excel_status}",
        )
        return {
            "status": "completed",
            "excel_status": excel_status,
            "stats": self.stats,
            "processed_rows": self.processed_rows,
            "transitions": self.state_transitions,
            "logs": self.logger.entries,
        }

    def run(self, flush_excel: bool = True, clear_queue_on_success: bool = False) -> Dict[str, Any]:
        self.state_init()
        while self.state != "END_PROCESS":
            if self.state == "GET_TRANSACTION_DATA":
                item = self.state_get_transaction_data()
                if item is not None:
                    self.state_process_transaction(item)
            else:
                break
        return self.state_end_process(
            flush_excel=flush_excel,
            clear_queue_on_success=clear_queue_on_success,
        )


def run_re_framework_demo(
    max_retry_number: int = 2,
    simulate_system_error: bool = False,
    flush_excel: bool = False,
) -> Dict[str, Any]:
    """
    Runs the RE Framework on uipath_queue.csv. If the queue is empty, runs on a
    safe sample batch (without mutating Resume_Results.xlsx) so examiners can
    always see BusinessRuleException vs SystemException + Retry in action.
    """
    runner = REFrameworkRunner(
        max_retry_number=max_retry_number,
        simulate_system_error=simulate_system_error,
    )
    items = read_queue_items(QUEUE_CSV)
    used_sample = False
    if not items:
        used_sample = True
        runner.queue = [
            {
                "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "Candidate Name": "Demo Candidate",
                "Job Title": "AI / ML Engineer",
                "Company": "Vertex AI Labs",
                "Match Score (%)": "84",
            },
            {
                "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "Candidate Name": "",
                "Job Title": "Data Analyst",
                "Company": "Northwind Analytics",
                "Match Score (%)": "72",
            },
            {
                "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "Candidate Name": "Rijul Sharma",
                "Job Title": "Python Backend Engineer",
                "Company": "CoreStack Systems",
                "Match Score (%)": "68",
            },
        ]
        runner.stats["total"] = len(runner.queue)
        runner.logger.log("INFO", "INIT", "uipath_queue.csv empty; loaded 3 sample transactions for RE Framework demo.")
        runner._transition("GET_TRANSACTION_DATA", "Sample batch initialized")
        while runner.state != "END_PROCESS":
            if runner.state == "GET_TRANSACTION_DATA":
                item = runner.state_get_transaction_data()
                if item is not None:
                    runner.state_process_transaction(item)
            else:
                break
        result = runner.state_end_process(flush_excel=False, clear_queue_on_success=False)
    else:
        result = runner.run(flush_excel=flush_excel, clear_queue_on_success=False)

    result["used_sample_batch"] = used_sample
    return result

