# 📘 CA212E Syllabus Mapping — Robotic Agentic Automation (KIET University)

This document maps **every Course Outcome (CO1–CO5)** and **every Unit (Units 1–5)** from the `CA212E: Robotic Agentic Automation` syllabus directly to working files, API endpoints, and UI tabs in this project.

Launch the app:
```powershell
python resume_analyzer.py
```
- **Main Dashboard (Job Matching + Resume Analysis):** `http://127.0.0.1:7860/`
- **Interactive Syllabus Lab (Units 1–5):** `http://127.0.0.1:7860/lab`
- **Gradio Fallback UI:** `http://127.0.0.1:7860/gradio`

---

## ✅ Unit-by-Unit Coverage Matrix

### Unit 1 — LLMs & RAG Foundations (CO1)
| Syllabus Topic / Hands-on | Implementation |
|---|---|
| Generative AI & LLMs | `resume_analyzer.py` (`call_llm()` with Groq `openai/gpt-oss-120b`) |
| Prompt Engineering (Zero-Shot, Few-Shot, Chain-of-Thought, Structured JSON) | `rag_engine.py` (`PROMPT_STRATEGIES`) + `resume_analyzer.py` (JSON-mode prompts) |
| RAG Pipeline & Architecture | `rag_engine.py` (`chunk_text` → `DenseEmbedder` → `FAISSVectorStore` → retrieve → generate) |
| Vector Database (FAISS) | `rag_engine.py` (`faiss.IndexFlatIP` with L2-normalized cosine similarity) |
| **Hands-on: Chat with PDFs** | `/lab` → **Unit 1: RAG & PDF** tab (`POST /api/rag/index`, `POST /api/chat-pdf`, `POST /api/rag/match-jobs`) |

### Unit 2 — Agentic AI Systems (CO2)
| Syllabus Topic / Hands-on | Implementation |
|---|---|
| Agent Architecture (LLM, Tools, Memory) | `agent_system.py` (`ConversationMemory`, `ToolRegistry`, `call_llm`) |
| ReAct Framework (`Plan → Execute → Observe`) | `agent_system.py` (`ReActStep` trace logged across every cycle & shown in `/lab`) |
| Multi-Agent Systems | `agent_system.py` (`MultiAgentOrchestrator` coordinating `ResumeParserAgent`, `RAGRetrieverAgent`, `GapAnalystAgent`, `CareerCoachAgent`) |
| RAG + Agent Integration | `POST /api/agent/run` uses FAISS `index_resume_faiss` + `search_jobs_faiss` inside ReAct |
| **Case Study: Real-Time Voice / Chat Agent** | `/lab` → **Unit 2: Agents & Voice** tab using Browser Web Speech API (STT + TTS) + `POST /api/voice-agent` |

### Unit 3 — UiPath Studio Basics (CO3)
| Syllabus Topic / Hands-on | Implementation |
|---|---|
| Studio, Robot, Orchestrator | `uipath_bot/SETUP_GUIDE.md` + `uipath_bot/WORKFLOW_BLUEPRINT_UNITS_3_4_5.md` |
| Variables & Arguments (`in_`, `out_`) | Defined in `uipath_bot/WORKFLOW_BLUEPRINT_UNITS_3_4_5.md` (`in_CsvPath`, `in_ExcelPath`, `dtResults`, `out_RowsWritten`) |
| Control Flow (`If`, `Switch`, `For Each Row`) | Blueprint + mirrored in `re_framework.py` (`_classify_tier` Switch: Tier A ≥80, Tier B ≥60, Tier C <60) |

### Unit 4 — Data Manipulation & UI Automation (CO4)
| Syllabus Topic / Hands-on | Implementation |
|---|---|
| Data Tables & Excel Automation | `uipath_exporter.py` (`uipath_queue.csv`), `excel_writer.py` (COM automation → `Resume_Results.xlsx`), `/api/rpa/queue` viewer in `/lab` |
| UI Activities (`Click`, `Type Into`) | `uipath_bot/WORKFLOW_BLUEPRINT_UNITS_3_4_5.md` (Excel-to-Web data entry bot) |
| Selectors & Descriptors | Dynamic wildcard & anchor selector templates documented in `WORKFLOW_BLUEPRINT_UNITS_3_4_5.md` |

### Unit 5 — Advanced Automation, Debugging & RE Framework (CO5)
| Syllabus Topic / Hands-on | Implementation |
|---|---|
| Recording Techniques (Web, Desktop, Citrix) | Documented with step-by-step lab guide in `uipath_bot/WORKFLOW_BLUEPRINT_UNITS_3_4_5.md` |
| Debugging Tools (Breakpoints, Step Into, Watch) | Documented in `uipath_bot/WORKFLOW_BLUEPRINT_UNITS_3_4_5.md` + Python live trace |
| Exception Handling (`Try-Catch`, Logging) | `re_framework.py` (`FrameworkLogger` → `logs/re_framework.log`) |
| **RE Framework State Machine** (`Init` → `Get Transaction Data` → `Process Transaction` → `End Process`) | `re_framework.py` (`REFrameworkRunner`) + `/lab` → **Unit 5: RE Framework** tab |
| System vs Business Exceptions & Retry Logic | `BusinessRuleException` (skip, no retry) vs `SystemException` (retry up to `MaxRetryNumber`) |
| Queue-based Processing & Orchestrator | `uipath_queue.csv` transaction queue + `/api/re-framework/run` & `/api/re-framework/logs` |

---

## 🎯 Quick Viva Demo Script (3 Minutes)
1. **Open `http://127.0.0.1:7860/lab`**
2. **Unit 1:** Upload a resume PDF → click **Index in FAISS** → click **Semantic Job Match** → ask a question in **Chat with PDFs** switching between *Zero-Shot*, *Few-Shot*, and *Chain-of-Thought*.
3. **Unit 2:** Go to **Unit 2: Agents & Voice** → click **Run ReAct Workflow** to show the 4-agent `Plan → Execute → Observe` trace → click **Start Speaking** to demo the live Voice Agent.
4. **Unit 3–4:** Open **Unit 3–4: UiPath** tab → click **Refresh** to show the queued DataTable rows written automatically for `Resume_Results.xlsx`.
5. **Unit 5:** Open **Unit 5: RE Framework** tab → leave *Simulate transient SystemException* checked → click **Run RE Framework** → point out `Retry 1/2`, `BusinessRuleException (NO RETRY)`, state transitions, and structured logs in `logs/re_framework.log`.

