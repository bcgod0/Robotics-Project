# 🤖 UiPath Setup Guide — Resume Analyzer Excel Logger

> [!IMPORTANT]
> **Do NOT open `project.json` directly** — UiPath Studio 26.10 will reject externally-generated project files with "Error detecting project version".
> Follow Step 1 below to create a fresh project in Studio, then build the workflow inside it.

This guide walks you through setting up the UiPath bot that picks up
results from the AI Resume Analyzer and writes them to an Excel sheet.

---

## 📋 What Gets Written to Excel

Every time you analyze a resume in the web app, a row is automatically
logged to `uipath_queue.csv` with these columns:

| Timestamp | Candidate Name | Job Title | Company | Match Score (%) |
|-----------|---------------|-----------|---------|-----------------|
| 2026-11-22 21:30:00 | Rijul Sharma | ML Engineer | Google | 87 |

The UiPath bot reads this CSV and appends the rows to **`Resume_Results.xlsx`**.

---

## 🛠️ Prerequisites

| Requirement | Version |
|-------------|---------|
| UiPath Studio | 2023.4 or later |
| UiPath.Excel.Activities | ≥ 2.21 (install via Manage Packages) |
| UiPath.System.Activities | ≥ 23.x (usually pre-installed) |
| Microsoft Excel | 2016+ (or use the Excel plugin in Studio) |

---

## 🚀 Step-by-Step Setup in UiPath Studio

### Step 1 — Create a NEW Project in Studio

> [!WARNING]
> Do **not** open the existing `project.json` — Studio 26.10 will throw "Error detecting project version" on externally generated files.

1. Launch **UiPath Studio**
2. Click **New Project → Process**
3. Fill in:
   - **Name:** `ResumeAnalyzerExcelLogger`
   - **Location:** `C:\Users\rijul\Desktop\Projects\Robotics Project\uipath_bot\`
   - **Language:** VB
   - **Target Framework:** Windows – Legacy *(or Windows if shown)*
4. Click **Create**
5. Studio opens `Main.xaml` automatically — this is where you'll build the workflow

---

### Step 2 — Build the Workflow (Designer)

Open `Main.xaml`. Build the following activity sequence:

#### 🔷 Add Variables (Variables panel at bottom)

| Name | Type | Default Value |
|------|------|---------------|
| `csvFilePath` | String | `"C:\Users\rijul\Desktop\Projects\Robotics Project\uipath_queue.csv"` |
| `excelFilePath` | String | `"C:\Users\rijul\Desktop\Projects\Robotics Project\Resume_Results.xlsx"` |
| `dtResults` | DataTable | *(leave empty)* |
| `dtAll` | DataTable | *(leave empty)* |
| `lastRow` | Int32 | `2` |

---

#### 🔷 Activity Sequence

```
Sequence: "Resume Analyzer → Excel Logger"
│
├─ Assign: csvFilePath   ← hardcode path or use in_csvPath argument
├─ Assign: excelFilePath ← hardcode path or use in_excelPath argument
│
│  ─── PHASE 1: Wait for the queue file ───
├─ While: Not File.Exists(csvFilePath)
│    └─ Delay: 00:00:10
│
│  ─── PHASE 2: Read CSV ───
├─ Read CSV File
│    FilePath   : csvFilePath
│    HasHeaders : ✅ True
│    DataTable  : dtResults   ← output variable
│
│  ─── PHASE 3: Bail if empty ───
├─ If: dtResults.Rows.Count = 0
│    Then → Log Message "Queue empty" → Return
│
│  ─── PHASE 4: Write to Excel ───
├─ Use Excel File  (or Excel Application Scope)
│    FilePath      : excelFilePath
│    CreateNewFile : ✅ True
│    │
│    ├─ Read Range → SheetName:"Results" Range:"A1:E1" → dtAll
│    │
│    ├─ If: dtAll.Rows.Count = 0  (header missing)
│    │    Then → Write Cell A1="Timestamp"
│    │         → Write Cell B1="Candidate Name"
│    │         → Write Cell C1="Job Title"
│    │         → Write Cell D1="Company"
│    │         → Write Cell E1="Match Score (%)"
│    │
│    ├─ Read Range → SheetName:"Results" → dtAll   (get full count)
│    ├─ Assign: lastRow = dtAll.Rows.Count + 2
│    │
│    └─ For Each Row in dtResults
│         ├─ Write Cell: "A" + lastRow.ToString = currentRow("Timestamp")
│         ├─ Write Cell: "B" + lastRow.ToString = currentRow("Candidate Name")
│         ├─ Write Cell: "C" + lastRow.ToString = currentRow("Job Title")
│         ├─ Write Cell: "D" + lastRow.ToString = currentRow("Company")
│         ├─ Write Cell: "E" + lastRow.ToString = currentRow("Match Score (%)")
│         └─ Assign: lastRow = lastRow + 1
│
│  ─── PHASE 5: Clear queue ───
├─ Delete File: csvFilePath
│
└─ Log Message: "✅ Done — rows written: " + dtResults.Rows.Count.ToString
```

---

### Step 3 — Install Packages

1. Go to **Manage Packages** (hamburger menu or Ctrl+P)
2. Search and install:
   - `UiPath.Excel.Activities` (≥ 2.21)
3. Click **Save**

---

### Step 4 — Run & Test

1. Start the Resume Analyzer:
   ```powershell
   cd "C:\Users\rijul\Desktop\Projects\Robotics Project"
   python resume_analyzer.py
   ```
2. Open the browser → analyze a resume against a job description
3. A file `uipath_queue.csv` will appear in the project folder
4. In UiPath Studio, click **▶ Run** (or press F5)
5. The bot reads the CSV → writes to `Resume_Results.xlsx` → deletes the queue

---

## 🔄 Automation Mode (Scheduled / Trigger)

To run the bot **automatically** whenever a new CSV appears:

### Option A — UiPath Attended Automation (manual trigger)
Run from Studio/UiPath Assistant whenever you want to flush the queue.

### Option B — Scheduled via UiPath Orchestrator
1. Publish the bot to Orchestrator
2. Create a **Time Trigger** (e.g., every 5 minutes)
3. The bot will check for the CSV, process it, and exit cleanly if empty

### Option C — Windows Task Scheduler (no Orchestrator)
Create a `.bat` file:
```bat
"C:\Program Files\UiPath\Studio\UiPath.exe" -file "C:\Users\rijul\Desktop\Projects\Robotics Project\uipath_bot\Main.xaml"
```
Schedule it to run every 5–10 minutes.

---

## 📂 File Map

```
Robotics Project/
├── resume_analyzer.py        ← Main app (now auto-logs to CSV on analyze)
├── uipath_exporter.py        ← Python bridge: writes uipath_queue.csv
├── uipath_queue.csv          ← 🔄 Auto-created by app, consumed by UiPath bot
├── Resume_Results.xlsx       ← 📊 Created/updated by UiPath bot
└── uipath_bot/
    ├── Main.xaml             ← UiPath workflow (build in Studio)
    ├── project.json          ← UiPath project descriptor
    └── SETUP_GUIDE.md        ← This file
```

---

## 🐛 Troubleshooting

| Problem | Fix |
|---------|-----|
| `uipath_queue.csv` not created | Check that the app ran an analysis and printed `[uipath_exporter] ✅ Logged` in the console |
| Excel file not found | Ensure `excelFilePath` variable points to a writable path |
| Duplicate headers in Excel | The bot checks for existing headers; run once then inspect `Resume_Results.xlsx` |
| Bot errors on empty CSV | Add a `File.Exists` check before `Read CSV` (shown above in Phase 1) |
| `Read CSV` activity missing | Install `UiPath.System.Activities` from Manage Packages |

