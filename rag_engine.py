"""
rag_engine.py — Unit 1: LLMs & RAG Foundations (CA212E Syllabus)
================================================================
Implements a complete Retrieval-Augmented Generation (RAG) pipeline using:
  - Text chunking with overlap
  - Vector embeddings (SentenceTransformer with fast local TF-IDF fallback)
  - FAISS Vector Database (IndexFlatIP with L2-normalized cosine similarity)
  - Prompt Engineering strategies: Zero-Shot, Few-Shot, Chain-of-Thought
  - Hands-on: Chat with PDFs (grounded Q&A with citations & similarity scores)
  - Semantic Job Retrieval over sample_jobs.json
"""

import json
import os
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

# ── FAISS Import ─────────────────────────────────────────────────────────────
try:
    import faiss  # type: ignore
    FAISS_AVAILABLE = True
except ImportError:
    faiss = None
    FAISS_AVAILABLE = False

# ── Embedding Backend (SentenceTransformer → TF-IDF fallback) ────────────────
_ST_MODEL = None
_ST_CHECKED = False


def _get_sentence_transformer():
    """Try loading local cached sentence-transformers model; return None if unavailable."""
    global _ST_MODEL, _ST_CHECKED
    if _ST_CHECKED:
        return _ST_MODEL
    _ST_CHECKED = True
    try:
        # Only load if explicitly requested via env var to keep startup instant in offline demos
        if os.environ.get("USE_SENTENCE_TRANSFORMERS", "0") == "1":
            from sentence_transformers import SentenceTransformer
            _ST_MODEL = SentenceTransformer("all-MiniLM-L6-v2")
            print("✅ [RAG] Loaded SentenceTransformer (all-MiniLM-L6-v2)")
    except Exception as exc:
        print(f"Notice [RAG]: SentenceTransformer unavailable ({exc}). Using local TF-IDF vectorizer.")
        _ST_MODEL = None
    return _ST_MODEL


def _l2_normalize(vectors: np.ndarray) -> np.ndarray:
    """L2-normalize rows so inner product equals cosine similarity."""
    vectors = np.asarray(vectors, dtype=np.float32)
    if vectors.ndim == 1:
        vectors = vectors.reshape(1, -1)
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return vectors / norms


class DenseEmbedder:
    """
    Produces normalized float32 dense vectors for FAISS indexing.
    Uses SentenceTransformer when USE_SENTENCE_TRANSFORMERS=1, otherwise
    fits a lightweight scikit-learn TfidfVectorizer (zero network required).
    """

    def __init__(self):
        self.backend = "tfidf"
        self.vectorizer = None
        self.st_model = _get_sentence_transformer()
        if self.st_model is not None:
            self.backend = "sentence-transformers/all-MiniLM-L6-v2"

    def fit_transform(self, texts: List[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 1), dtype=np.float32)
        if self.st_model is not None:
            emb = self.st_model.encode(texts, convert_to_numpy=True)
            return _l2_normalize(emb)

        from sklearn.feature_extraction.text import TfidfVectorizer
        self.vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            max_features=2048,
            sublinear_tf=True,
        )
        matrix = self.vectorizer.fit_transform(texts).toarray()
        if matrix.shape[1] == 0:
            # Handle edge case where all tokens are stop words
            self.vectorizer = TfidfVectorizer(ngram_range=(1, 1), max_features=256)
            matrix = self.vectorizer.fit_transform(texts).toarray()
        return _l2_normalize(matrix)

    def transform(self, texts: List[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 1), dtype=np.float32)
        if self.st_model is not None:
            emb = self.st_model.encode(texts, convert_to_numpy=True)
            return _l2_normalize(emb)
        if self.vectorizer is None:
            raise ValueError("Embedder has not been fitted yet.")
        matrix = self.vectorizer.transform(texts).toarray()
        return _l2_normalize(matrix)


# ── Text Chunking ────────────────────────────────────────────────────────────
def chunk_text(text: str, chunk_size: int = 450, overlap: int = 80) -> List[str]:
    """Split text into overlapping character chunks aligned on word boundaries."""
    cleaned = " ".join((text or "").split())
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: List[str] = []
    start = 0
    total = len(cleaned)
    while start < total:
        end = min(start + chunk_size, total)
        if end < total:
            split_at = cleaned.rfind(" ", start, end)
            if split_at > start + chunk_size // 2:
                end = split_at
        chunk = cleaned[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= total:
            break
        start = max(end - overlap, start + 1)
    return chunks


# ── Generic FAISS Vector Store ───────────────────────────────────────────────
class FAISSVectorStore:
    """Thin, transparent wrapper around FAISS IndexFlatIP (cosine similarity)."""

    def __init__(self, name: str = "default"):
        self.name = name
        self.embedder = DenseEmbedder()
        self.index = None
        self.vectors: Optional[np.ndarray] = None
        self.documents: List[Dict[str, Any]] = []
        self.dimension: int = 0

    @property
    def count(self) -> int:
        return len(self.documents)

    def build(self, documents: List[Dict[str, Any]], text_key: str = "text") -> Dict[str, Any]:
        """Embed documents and build the FAISS index."""
        texts = [str(doc.get(text_key, "")) for doc in documents]
        if not texts:
            self.documents = []
            self.index = None
            self.vectors = None
            self.dimension = 0
            return {"status": "empty", "indexed": 0, "backend": self.embedder.backend}

        vectors = self.embedder.fit_transform(texts)
        self.vectors = vectors
        self.dimension = int(vectors.shape[1])
        self.documents = list(documents)

        if FAISS_AVAILABLE:
            index = faiss.IndexFlatIP(self.dimension)
            index.add(vectors)
            self.index = index
            engine = "FAISS IndexFlatIP"
        else:
            self.index = None
            engine = "NumPy Cosine Fallback"

        return {
            "status": "ok",
            "store": self.name,
            "indexed": len(self.documents),
            "dimension": self.dimension,
            "embedding_backend": self.embedder.backend,
            "vector_engine": engine,
        }

    def search(self, query: str, top_k: int = 4) -> List[Dict[str, Any]]:
        """Return top-k most similar documents with cosine similarity scores."""
        if not self.documents or not (query or "").strip():
            return []
        k = min(max(1, top_k), len(self.documents))
        q_vec = self.embedder.transform([query])

        if FAISS_AVAILABLE and self.index is not None:
            scores, indices = self.index.search(q_vec, k)
            score_list = scores[0].tolist()
            idx_list = indices[0].tolist()
        else:
            sims = np.dot(self.vectors, q_vec.T).flatten()
            idx_list = np.argsort(sims)[::-1][:k].tolist()
            score_list = [float(sims[i]) for i in idx_list]

        results: List[Dict[str, Any]] = []
        for rank, (idx, score) in enumerate(zip(idx_list, score_list), start=1):
            if idx < 0 or idx >= len(self.documents):
                continue
            item = dict(self.documents[idx])
            item["rank"] = rank
            item["score"] = round(float(score), 4)
            results.append(item)
        return results


# ── Resume RAG Store (Chat with PDFs) ────────────────────────────────────────
class ResumeRAGStore:
    """Manages FAISS index for the currently uploaded resume PDF."""

    def __init__(self):
        self.store = FAISSVectorStore(name="resume_pdf")
        self.source_name: str = ""
        self.raw_text: str = ""

    def index_resume(self, text: str, source_name: str = "resume.pdf",
                     chunk_size: int = 450, overlap: int = 80) -> Dict[str, Any]:
        self.source_name = source_name
        self.raw_text = (text or "").strip()
        chunks = chunk_text(self.raw_text, chunk_size=chunk_size, overlap=overlap)
        docs = [
            {"chunk_id": i, "source": source_name, "text": c}
            for i, c in enumerate(chunks, start=1)
        ]
        meta = self.store.build(docs, text_key="text")
        meta["source_name"] = source_name
        meta["characters"] = len(self.raw_text)
        return meta

    def retrieve(self, query: str, top_k: int = 4) -> List[Dict[str, Any]]:
        return self.store.search(query, top_k=top_k)

    def info(self) -> Dict[str, Any]:
        return {
            "indexed": self.store.count > 0,
            "source_name": self.source_name,
            "chunks": self.store.count,
            "dimension": self.store.dimension,
            "embedding_backend": self.store.embedder.backend,
            "vector_engine": "FAISS IndexFlatIP" if FAISS_AVAILABLE else "NumPy Cosine Fallback",
        }


# ── Job Knowledge Base Store (sample_jobs.json in FAISS) ─────────────────────
class JobRAGStore:
    """Indexes sample_jobs.json in FAISS for semantic job recommendation."""

    def __init__(self, jobs_path: Optional[str] = None):
        self.store = FAISSVectorStore(name="jobs_catalog")
        self.jobs_path = jobs_path or os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "sample_jobs.json"
        )
        self.loaded = False

    def ensure_loaded(self) -> Dict[str, Any]:
        if self.loaded and self.store.count > 0:
            return {"status": "cached", "indexed": self.store.count}
        if not os.path.isfile(self.jobs_path):
            return {"status": "missing", "indexed": 0}
        with open(self.jobs_path, "r", encoding="utf-8") as f:
            jobs = json.load(f)
        docs = []
        for idx, job in enumerate(jobs, start=1):
            skills_str = ", ".join(job.get("required_skills", []))
            blob = (
                f"{job.get('title', '')} at {job.get('company', '')}. "
                f"Required skills: {skills_str}. {job.get('description', '')}"
            )
            docs.append({
                "job_id": idx,
                "title": job.get("title", "Role"),
                "company": job.get("company", "Company"),
                "required_skills": job.get("required_skills", []),
                "description": job.get("description", ""),
                "text": blob,
            })
        meta = self.store.build(docs, text_key="text")
        self.loaded = True
        return meta

    def search_jobs(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        self.ensure_loaded()
        return self.store.search(query, top_k=top_k)


# ── Prompt Engineering Templates (Unit 1) ────────────────────────────────────
PROMPT_STRATEGIES: Dict[str, str] = {
    "zero_shot": (
        "You are a precise AI Career & Resume Assistant. "
        "Answer the user's question strictly using the provided resume context. "
        "If the context does not contain the answer, say so clearly."
    ),
    "few_shot": (
        "You are a precise AI Career & Resume Assistant. Follow these examples:\n"
        "Example Q: 'What Python frameworks does the candidate know?'\n"
        "Example A: 'Based on Chunk 2, the candidate has hands-on experience with FastAPI and Django.'\n"
        "Example Q: 'Does the candidate have Kubernetes certification?'\n"
        "Example A: 'The provided resume context does not mention any Kubernetes certification.'\n\n"
        "Now answer the user's question strictly from the retrieved context and cite chunk numbers."
    ),
    "chain_of_thought": (
        "You are an analytical AI Career & Resume Assistant. "
        "Use step-by-step Chain-of-Thought reasoning:\n"
        "1. Identify which retrieved chunk(s) relate to the question.\n"
        "2. Extract exact facts/skills/metrics from those chunks.\n"
        "3. Synthesize a clear, concise final answer citing chunk numbers.\n"
        "Never fabricate facts not present in the context."
    ),
}


def chat_with_pdf(
    question: str,
    rag_store: ResumeRAGStore,
    call_llm_fn: Optional[Callable[..., str]] = None,
    prompt_mode: str = "chain_of_thought",
    top_k: int = 4,
    chat_history: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    """
    Unit 1 Hands-on: Chat with PDFs using FAISS RAG retrieval + Prompt Engineering.
    """
    if rag_store.store.count == 0:
        return {
            "status": "error",
            "message": "No resume PDF is indexed in FAISS yet. Please upload or index a resume first.",
        }

    retrieved = rag_store.retrieve(question, top_k=top_k)
    context_blocks = [
        f"[Chunk {item['chunk_id']} | similarity={item['score']}]\n{item['text']}"
        for item in retrieved
    ]
    context_text = "\n\n".join(context_blocks)

    mode_key = prompt_mode if prompt_mode in PROMPT_STRATEGIES else "zero_shot"
    system_prompt = PROMPT_STRATEGIES[mode_key]

    history_snippet = ""
    if chat_history:
        recent = chat_history[-4:]
        history_snippet = "\nRecent Conversation:\n" + "\n".join(
            f"{m.get('role', 'user').title()}: {m.get('content', '')}" for m in recent
        )

    user_prompt = (
        f"Retrieved Resume Context:\n{context_text}\n"
        f"{history_snippet}\n\n"
        f"User Question: {question}"
    )

    answer = ""
    used_llm = False
    if call_llm_fn is not None:
        try:
            answer = call_llm_fn(system_prompt, user_prompt, json_mode=False, temperature=0.2)
            used_llm = True
        except Exception as exc:
            answer = (
                f"(LLM call unavailable: {exc})\n\n"
                f"Top retrieved passage from Chunk {retrieved[0]['chunk_id']}:\n{retrieved[0]['text']}"
            )
    else:
        answer = (
            f"Top retrieved passage from Chunk {retrieved[0]['chunk_id']}:\n{retrieved[0]['text']}"
        )

    return {
        "status": "ok",
        "question": question,
        "answer": answer,
        "prompt_mode": mode_key,
        "used_llm": used_llm,
        "vector_engine": rag_store.info()["vector_engine"],
        "sources": retrieved,
    }


# Shared global instances used by FastAPI endpoints
resume_rag_store = ResumeRAGStore()
job_rag_store = JobRAGStore()

