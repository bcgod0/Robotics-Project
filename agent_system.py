"""
agent_system.py — Unit 2: Agentic AI Systems (CA212E Syllabus)
==============================================================
Implements:
  1. Agent Architecture: LLM + Tools Registry + Conversation Memory
  2. ReAct Framework: Explicit Plan → Execute → Observe loop with structured trace
  3. Multi-Agent System (4 specialized agents coordinated by an Orchestrator):
       - ResumeParserAgent  : Extracts structured profile & indexes PDF into FAISS
       - RAGRetrieverAgent  : Retrieves matching jobs / resume chunks via FAISS
       - GapAnalystAgent    : Performs deep skill gap & ATS analysis
       - CareerCoachAgent   : Conversational Q&A (supports Chat & Voice Agent UI)
  4. RAG + Agent Integration
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional


# ── 1. Conversation Memory ───────────────────────────────────────────────────
class ConversationMemory:
    """Short-term rolling memory buffer for the agentic system."""

    def __init__(self, max_turns: int = 12):
        self.max_turns = max_turns
        self.messages: List[Dict[str, str]] = []
        self.facts: Dict[str, Any] = {}

    def add(self, role: str, content: str, agent: str = "orchestrator") -> None:
        self.messages.append({
            "timestamp": datetime.now().strftime("%H:%M:%S"),
            "role": role,
            "agent": agent,
            "content": content,
        })
        if len(self.messages) > self.max_turns:
            self.messages = self.messages[-self.max_turns:]

    def remember(self, key: str, value: Any) -> None:
        self.facts[key] = value

    def recall(self, key: str, default: Any = None) -> Any:
        return self.facts.get(key, default)

    def get_history(self) -> List[Dict[str, str]]:
        return list(self.messages)

    def summary(self) -> Dict[str, Any]:
        return {
            "turns_stored": len(self.messages),
            "max_turns": self.max_turns,
            "known_facts": list(self.facts.keys()),
            "messages": list(self.messages),
        }

    def clear(self) -> None:
        self.messages.clear()
        self.facts.clear()


# ── 2. Tool Registry ─────────────────────────────────────────────────────────
@dataclass
class AgentTool:
    name: str
    description: str
    owner_agent: str
    fn: Callable[..., Any]


class ToolRegistry:
    def __init__(self):
        self._tools: Dict[str, AgentTool] = {}

    def register(self, name: str, description: str, owner_agent: str, fn: Callable[..., Any]) -> None:
        self._tools[name] = AgentTool(name=name, description=description, owner_agent=owner_agent, fn=fn)

    def call(self, name: str, **kwargs) -> Any:
        if name not in self._tools:
            raise KeyError(f"Unknown tool: {name}")
        return self._tools[name].fn(**kwargs)

    def list_tools(self) -> List[Dict[str, str]]:
        return [
            {"name": t.name, "description": t.description, "owner_agent": t.owner_agent}
            for t in self._tools.values()
        ]


# ── 3. ReAct Trace Step ──────────────────────────────────────────────────────
@dataclass
class ReActStep:
    step_num: int
    agent: str
    phase: str          # "Plan" | "Execute" | "Observe"
    thought: str
    tool: Optional[str] = None
    output_summary: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "step": self.step_num,
            "agent": self.agent,
            "phase": self.phase,
            "thought": self.thought,
            "tool": self.tool,
            "output_summary": self.output_summary,
            "timestamp": self.timestamp,
        }


# ── 4. Multi-Agent Orchestrator ──────────────────────────────────────────────
class MultiAgentOrchestrator:
    """
    Coordinates 4 specialized agents using explicit ReAct (Plan → Execute → Observe)
    cycles backed by FAISS RAG tools and ConversationMemory.
    """

    def __init__(
        self,
        extract_skills_fn: Callable[[str], dict],
        analyze_gap_fn: Callable[[dict, dict], dict],
        call_llm_fn: Optional[Callable[..., str]],
        resume_rag_store: Any,
        job_rag_store: Any,
        queue_log_fn: Optional[Callable[..., Any]] = None,
    ):
        self.memory = ConversationMemory(max_turns=16)
        self.tools = ToolRegistry()
        self.trace: List[ReActStep] = []

        self._extract_skills_fn = extract_skills_fn
        self._analyze_gap_fn = analyze_gap_fn
        self._call_llm_fn = call_llm_fn
        self._resume_rag = resume_rag_store
        self._job_rag = job_rag_store
        self._queue_log_fn = queue_log_fn

        # Register tools
        self.tools.register(
            "extract_resume_profile",
            "Parse raw resume text into structured JSON (skills, experience, education, certs).",
            "ResumeParserAgent",
            lambda text: self._extract_skills_fn(text),
        )
        self.tools.register(
            "index_resume_faiss",
            "Chunk resume text and build a FAISS cosine-similarity index for RAG.",
            "ResumeParserAgent",
            lambda text, source="resume.pdf": self._resume_rag.index_resume(text, source_name=source),
        )
        self.tools.register(
            "search_jobs_faiss",
            "Retrieve top-K semantically matching jobs from sample_jobs.json using FAISS.",
            "RAGRetrieverAgent",
            lambda query, top_k=5: self._job_rag.search_jobs(query, top_k=top_k),
        )
        self.tools.register(
            "query_resume_rag",
            "Retrieve top-K relevant resume passages from FAISS for Chat with PDF / Voice Q&A.",
            "CareerCoachAgent",
            lambda query, top_k=4: self._resume_rag.retrieve(query, top_k=top_k),
        )
        self.tools.register(
            "run_gap_analysis",
            "Compare candidate profile vs target job and generate ATS keywords + STAR bullets.",
            "GapAnalystAgent",
            lambda profile, job: self._analyze_gap_fn(profile, job),
        )
        if self._queue_log_fn is not None:
            self.tools.register(
                "enqueue_uipath_result",
                "Push top match row to uipath_queue.csv for RPA / RE Framework processing.",
                "Orchestrator",
                lambda candidate_name, job_title, company, match_score: self._queue_log_fn(
                    candidate_name=candidate_name,
                    job_title=job_title,
                    company=company,
                    match_score=match_score,
                ),
            )

    def _record(self, agent: str, phase: str, thought: str,
                tool: Optional[str] = None, output_summary: str = "") -> None:
        self.trace.append(
            ReActStep(
                step_num=len(self.trace) + 1,
                agent=agent,
                phase=phase,
                thought=thought,
                tool=tool,
                output_summary=output_summary,
            )
        )

    def run_rag_matching_workflow(
        self,
        resume_text: str,
        goal: str = "Find my best matching jobs and analyze skill gaps",
        top_k_jobs: int = 3,
        source_name: str = "uploaded_resume.pdf",
    ) -> Dict[str, Any]:
        """Execute full Multi-Agent Plan → Execute → Observe workflow with FAISS RAG."""
        self.trace = []
        self.memory.add("user", goal, agent="user")

        # ── Cycle 1: ResumeParserAgent ───────────────────────────────────────
        self._record(
            "ResumeParserAgent",
            "Plan",
            "Need to extract structured candidate profile and index resume chunks in FAISS for downstream agents.",
        )
        self._record(
            "ResumeParserAgent",
            "Execute",
            "Calling index_resume_faiss and extract_resume_profile.",
            tool="index_resume_faiss + extract_resume_profile",
        )
        index_meta = self.tools.call("index_resume_faiss", text=resume_text, source=source_name)
        profile = self.tools.call("extract_resume_profile", text=resume_text)
        skills = profile.get("skills", [])
        self.memory.remember("profile", profile)
        self._record(
            "ResumeParserAgent",
            "Observe",
            f"Indexed {index_meta.get('indexed', 0)} chunks into {index_meta.get('vector_engine')}. "
            f"Extracted {len(skills)} skills for {profile.get('name') or 'Candidate'}.",
            output_summary=", ".join(skills[:8]) or "No skills detected",
        )

        # ── Cycle 2: RAGRetrieverAgent ───────────────────────────────────────
        rag_query = f"Skills: {', '.join(skills)}. Experience: {' '.join(profile.get('experience', [])[:2])}"
        self._record(
            "RAGRetrieverAgent",
            "Plan",
            f"Retrieve top {top_k_jobs} semantically similar roles from FAISS job vector store.",
        )
        self._record(
            "RAGRetrieverAgent",
            "Execute",
            "Executing vector similarity search over sample_jobs.json.",
            tool="search_jobs_faiss",
        )
        matched_jobs = self.tools.call("search_jobs_faiss", query=rag_query, top_k=top_k_jobs)
        self.memory.remember("matched_jobs", matched_jobs)
        job_titles = [f"{j['title']} ({j['score']})" for j in matched_jobs]
        self._record(
            "RAGRetrieverAgent",
            "Observe",
            f"Retrieved {len(matched_jobs)} candidate roles via cosine similarity.",
            output_summary="; ".join(job_titles) or "None",
        )

        # ── Cycle 3: GapAnalystAgent ─────────────────────────────────────────
        top_job = matched_jobs[0] if matched_jobs else {
            "title": "Software Engineer",
            "company": "Target Company",
            "required_skills": [],
            "description": "",
        }
        self._record(
            "GapAnalystAgent",
            "Plan",
            f"Run deep 1-on-1 gap analysis against top RAG match: {top_job.get('title')} @ {top_job.get('company')}.",
        )
        self._record(
            "GapAnalystAgent",
            "Execute",
            "Invoking LLM gap analyst to score fit, ATS keywords, and STAR bullet points.",
            tool="run_gap_analysis",
        )
        analysis = self.tools.call("run_gap_analysis", profile=profile, job=top_job)
        score = analysis.get("match_percentage", 0)
        self.memory.remember("last_analysis", analysis)
        self._record(
            "GapAnalystAgent",
            "Observe",
            f"Match score computed: {score}%. Missing skills: {len(analysis.get('missing_skills', []))}.",
            output_summary=analysis.get("verdict_summary", "")[:160],
        )

        # ── Cycle 4: Orchestrator → RPA Queue Handoff ────────────────────────
        if self._queue_log_fn is not None:
            self._record(
                "Orchestrator",
                "Execute",
                "Handing off top result to UiPath CSV queue for Unit 5 RE Framework processing.",
                tool="enqueue_uipath_result",
            )
            try:
                self.tools.call(
                    "enqueue_uipath_result",
                    candidate_name=profile.get("name", "Unknown"),
                    job_title=top_job.get("title", "Unknown"),
                    company=top_job.get("company", "Unknown"),
                    match_score=score,
                )
                self._record(
                    "Orchestrator",
                    "Observe",
                    "Queued result in uipath_queue.csv successfully.",
                    output_summary=f"{profile.get('name', 'Candidate')} → {top_job.get('title')} ({score}%)",
                )
            except Exception as exc:
                self._record(
                    "Orchestrator",
                    "Observe",
                    f"Queue handoff skipped: {exc}",
                )

        summary_msg = (
            f"Analyzed {profile.get('name') or 'your resume'} ({len(skills)} skills). "
            f"Top FAISS RAG match is {top_job.get('title')} at {top_job.get('company')} "
            f"with a {score}% match score."
        )
        self.memory.add("assistant", summary_msg, agent="Orchestrator")

        return {
            "status": "ok",
            "goal": goal,
            "summary": summary_msg,
            "profile": profile,
            "index_meta": index_meta,
            "matched_jobs": matched_jobs,
            "top_job": top_job,
            "analysis": analysis,
            "react_trace": [s.to_dict() for s in self.trace],
            "memory": self.memory.summary(),
            "tools": self.tools.list_tools(),
        }

    def run_career_coach(
        self,
        question: str,
        prompt_mode: str = "chain_of_thought",
        chat_with_pdf_fn: Optional[Callable[..., Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Conversational / Voice agent turn backed by Memory + FAISS RAG."""
        self.memory.add("user", question, agent="user")
        step_log: List[Dict[str, Any]] = []

        step_log.append({
            "step": 1,
            "agent": "CareerCoachAgent",
            "phase": "Plan",
            "thought": "Retrieve relevant resume passages from FAISS and combine with conversation memory.",
            "tool": None,
        })

        rag_result: Dict[str, Any]
        if chat_with_pdf_fn is not None and self._resume_rag.store.count > 0:
            step_log.append({
                "step": 2,
                "agent": "CareerCoachAgent",
                "phase": "Execute",
                "thought": f"Querying FAISS index with prompt_mode='{prompt_mode}'.",
                "tool": "query_resume_rag",
            })
            rag_result = chat_with_pdf_fn(
                question=question,
                rag_store=self._resume_rag,
                call_llm_fn=self._call_llm_fn,
                prompt_mode=prompt_mode,
                chat_history=self.memory.get_history(),
            )
            answer = rag_result.get("answer", "")
            sources = rag_result.get("sources", [])
        else:
            step_log.append({
                "step": 2,
                "agent": "CareerCoachAgent",
                "phase": "Execute",
                "thought": "No PDF indexed yet; answering using stored memory and general LLM guidance.",
                "tool": "conversation_memory",
            })
            if self._call_llm_fn is not None:
                try:
                    profile = self.memory.recall("profile", {})
                    sys_prompt = (
                        "You are a concise, encouraging real-time Voice Career Coach AI. "
                        "Keep answers under 3 short sentences so they sound natural when spoken aloud."
                    )
                    user_prompt = f"Known profile: {profile}\nQuestion: {question}"
                    answer = self._call_llm_fn(sys_prompt, user_prompt, json_mode=False, temperature=0.3)
                except Exception as exc:
                    answer = f"I could not reach the LLM right now ({exc}). Please index a resume PDF or check GROQ_API_KEY."
            else:
                answer = "Please upload and index a resume PDF first so I can answer questions using RAG."
            sources = []

        self.memory.add("assistant", answer, agent="CareerCoachAgent")
        step_log.append({
            "step": 3,
            "agent": "CareerCoachAgent",
            "phase": "Observe",
            "thought": f"Generated response using {len(sources)} RAG source chunk(s).",
            "tool": None,
        })

        return {
            "status": "ok",
            "question": question,
            "answer": answer,
            "sources": sources,
            "react_trace": step_log,
            "memory": self.memory.summary(),
        }

