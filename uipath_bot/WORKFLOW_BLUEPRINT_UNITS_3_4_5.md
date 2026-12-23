# 🤖 UiPath Workflow Blueprint — Units 3, 4 & 5 (CA212E)

This blueprint complements `uipath_bot/SETUP_GUIDE.md` so you can build or explain every UiPath syllabus requirement cleanly inside **UiPath Studio** (without corrupting Studio 26.10's `project.json`).

---

## Unit 3 — Variables, Arguments & Control Flow

### Arguments (`Main.xaml`)
| Name | Direction | Type | Default |
|---|---|---|---|
| `in_CsvPath` | In | `String` | `"C:\Users\rijul\Desktop\Projects\Robotics Project\uipath_queue.csv"` |
| `in_ExcelPath` | In | `String` | `"C:\Users\rijul\Desktop\Projects\Robotics Project\Resume_Results.xlsx"` |
| `out_RowsWritten` | Out | `Int32` | `0` |

### Variables
| Name | Type | Purpose |
|---|---|---|
| `dtResults` | `DataTable` | Loaded rows from `uipath_queue.csv` |
| `intScore` | `Int32` | Parsed `Match Score (%)` |
| `strTier` | `String` | Output of `Switch` (`Tier A` / `Tier B` / `Tier C`) |
| `intRetryCount` | `Int32` | Retry counter for System Exceptions |

### Control Flow Sequence
```
1. If: System.IO.File.Exists(in_CsvPath)
   ├─ Then: Read CSV → dtResults
   └─ Else: Log Message ("Queue empty") → End
2. For Each Row (currentRow in dtResults)
   ├─ Assign: intScore = CInt(currentRow("Match Score (%)"))
   ├─ Switch (intScore \ 20)
   │    ├─ Case 4, 5 → Assign strTier = "Tier A (Strong Match)"
   │    ├─ Case 3    → Assign strTier = "Tier B (Moderate Match)"
   │    └─ Default   → Assign strTier = "Tier C (Skill Gap)"
   └─ Log Message: currentRow("Candidate Name").ToString + " → " + strTier
```

---

## Unit 4 — DataTables, Excel Automation & Excel-to-Web UI Automation

### Activities Used
1. **Read CSV** (`uipath_queue.csv`) → `dtResults`
2. **Filter Data Table** → keep rows where `Match Score (%) >= 60`
3. **Use Excel File** (`Resume_Results.xlsx`) → **Append Range** to sheet `Results`
4. **Use Application/Browser** (Job Tracker Web Form) → **For Each Row in `dtResults`**:
   - **Type Into** Candidate Name field
   - **Type Into** Job Title field
   - **Type Into** Match Score field
   - **Click** Submit button

### Dynamic Selector Example (for Web Data Entry)
```xml
<html app='chrome.exe' title='*Job Tracker*' />
<webctrl tag='INPUT' aaname='Candidate Name*' />
```
Using wildcard `*` makes the selector resilient to changing page titles/sessions.

---

## Unit 5 — Recording, Debugging & RE Framework

### Recording Techniques Comparison
- **Web Recording:** Browser DOM automation (`Click`, `Type Into` using HTML selectors).
- **Desktop Recording:** Native Windows apps (e.g., Notepad, Excel UI).
- **Citrix / Computer Vision:** Image/OCR-based automation when selectors are unavailable.

### Debugging Checklist in UiPath Studio
1. Place a **Breakpoint** (`F9`) on `Process Transaction`.
2. Run in **Debug Mode** (`F5`).
3. Use **Step Into** (`F11`) to inspect each activity one by one.
4. Monitor `dtResults`, `intScore`, and `strTier` in the **Watch / Locals** panel.

### RE Framework State Machine
```mermaid
stateDiagram-v2
    [*] --> Init
    Init --> GetTransactionData : Success
    Init --> EndProcess : System Exception
    GetTransactionData --> ProcessTransaction : New Queue Item
    GetTransactionData --> EndProcess : No More Data
    ProcessTransaction --> GetTransactionData : Success / BusinessRuleException
    ProcessTransaction --> Init : SystemException (Retry <= MaxRetryNumber)
    EndProcess --> [*]
```

The Python mirror of this exact state machine runs live at **`/lab` → Unit 5: RE Framework** (`re_framework.py`) and writes structured logs to `logs/re_framework.log`.

