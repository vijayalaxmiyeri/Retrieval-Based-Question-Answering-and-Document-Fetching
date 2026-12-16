from __future__ import annotations

from pathlib import Path
from uuid import uuid4
from typing import List, Optional
from datetime import datetime, timezone
import base64
import hashlib
import hmac
import json
import os
import re
import shutil
import sqlite3
import subprocess
import time

from dotenv import load_dotenv
try:
    from openai import OpenAI
except ImportError:
    OpenAI = None
import fitz
from docx import Document as DocxDocument
from fastapi import FastAPI, UploadFile, File, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env", override=True)
UPLOAD_DIR = ROOT / "uploads"
DB_PATH = ROOT / "documind.sqlite3"
QDRANT_PATH = ROOT / "qdrant_data"
COLLECTION = "documind_chunks"
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
VIDEO_DIR = UPLOAD_DIR / "videos"
VIDEO_DIR.mkdir(parents=True, exist_ok=True)

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY, filename TEXT NOT NULL, stored_path TEXT NOT NULL,
            extension TEXT NOT NULL, size INTEGER NOT NULL, pages_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS chunks (
            id TEXT PRIMARY KEY, document_id TEXT NOT NULL, filename TEXT NOT NULL,
            page INTEGER, chunk_index INTEGER NOT NULL, text TEXT NOT NULL,
            FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS videos (
            id TEXT PRIMARY KEY, filename TEXT NOT NULL, stored_path TEXT NOT NULL,
            size INTEGER NOT NULL, duration REAL, status TEXT NOT NULL DEFAULT 'uploaded',
            transcript_json TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS question_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT, question TEXT NOT NULL,
            answer TEXT NOT NULL, found INTEGER NOT NULL, language TEXT NOT NULL,
            answer_format TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS planner_tasks (
            id TEXT PRIMARY KEY, text TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS mock_exams (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, questions_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS mock_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT, exam_id TEXT NOT NULL,
            score INTEGER NOT NULL, total INTEGER NOT NULL, answers_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """)
init_db()

def current_user():
    return {"id": "local-workspace", "name": "Local Workspace", "email": "local@documind"}

app = FastAPI(
    title="DocuMind Advanced Study Assistant",
    description="Persistent document-grounded RAG, study generation, mock exams and analytics.",
    version="2.0.0"
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)

# Qdrant is the primary semantic index. TF-IDF remains an automatic local fallback.
qdrant = None
qdrant_ready = False
qdrant_error = None
try:
    from qdrant_client import QdrantClient
    from qdrant_client.models import Distance, VectorParams
    from fastembed import TextEmbedding
    qdrant = QdrantClient(path=str(QDRANT_PATH))
    embedding_model = TextEmbedding(model_name=EMBEDDING_MODEL)
    if not qdrant.collection_exists(COLLECTION):
        qdrant.create_collection(
            collection_name=COLLECTION,
            vectors_config=VectorParams(size=384, distance=Distance.COSINE)
        )
    qdrant_ready = True
except Exception as exc:
    embedding_model = None
    qdrant_error = f"{type(exc).__name__}: {str(exc)[:180]}"

documents = {}
chunks = []
index_built = False

class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=10)
    language: str = Field(default="English", pattern="^(English|Kannada|Hindi)$")
    answer_format: str = Field(default="Explain simply", pattern="^(Explain simply|2-mark answer|3-mark answer|4-mark answer|5-mark answer|6-mark answer|8-mark answer|10-mark answer)$")

class StudyRequest(BaseModel):
    document_id: Optional[str] = None
    limit: int = Field(default=8, ge=3, le=30)

class GenerateRequest(BaseModel):
    document_id: Optional[str] = None
    language: str = Field(default="English", pattern="^(English|Kannada|Hindi)$")
    count: int = Field(default=10, ge=3, le=30)
    marks: int = Field(default=5, ge=2, le=10)

class MockSubmit(BaseModel):
    exam_id: str
    answers: dict

class TaskPayload(BaseModel):
    text: str = Field(min_length=1, max_length=300)

@app.get("/api/ai/status")
def ai_status():
    """Return safe NVIDIA configuration diagnostics without exposing credentials."""
    key = os.getenv("NVIDIA_API_KEY", "").strip().strip('"').strip("'")
    configured = bool(
        key
        and key not in {
            "PASTE_YOUR_NEW_NVIDIA_API_KEY_HERE",
            "PASTE_YOUR_NVIDIA_API_KEY_HERE",
            "YOUR_NVIDIA_API_KEY",
        }
        and not key.lower().startswith("nvapi-your")
    )
    return {
        "provider": "NVIDIA",
        "base_url": os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1").strip().rstrip("/"),
        "model": os.getenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-bolt-e4b").strip(),
        "api_key_configured": configured,
        "note": "Model access depends on NVIDIA endpoint availability and your API key permissions."
    }


def nvidia_client():
    if OpenAI is None:
        return None
    key = os.getenv("NVIDIA_API_KEY", "").strip().strip('"').strip("'")
    if (
        not key
        or key.lower().startswith("nvapi-your")
        or key in {
            "PASTE_YOUR_NEW_NVIDIA_API_KEY_HERE",
            "PASTE_YOUR_NVIDIA_API_KEY_HERE",
            "YOUR_NVIDIA_API_KEY",
        }
    ):
        return None
    return OpenAI(
        base_url=os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1").strip().rstrip("/"),
        api_key=key, timeout=75.0, max_retries=1
    )

def call_nvidia(prompt: str, system: str = "You are DocuMind, a careful document-grounded study assistant.", max_tokens=1800):
    client = nvidia_client()
    if client is None:
        return None
    model = os.getenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-bolt-e4b").strip()
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,
            top_p=0.9,
            max_tokens=max(max_tokens, 4096),
            stream=False,
        )
        if not response.choices:
            return None
        content = response.choices[0].message.content
        if isinstance(content, list):
            content = "\n".join(
                part.get("text", "") if isinstance(part, dict) else str(part)
                for part in content
            )
        answer = str(content or "").strip()
        return answer or None
    except Exception as exc:
        # Keep local transcript-based features working if NVIDIA is unavailable.
        print(f"NVIDIA request failed; using local fallback: {type(exc).__name__}: {str(exc)[:180]}")
        return None

def clean_text(text: str) -> str:
    text = (text or "").replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()

def extract_file(path: Path, extension: str):
    pages = []
    if extension == ".pdf":
        with fitz.open(path) as pdf:
            for number, page in enumerate(pdf, start=1):
                text = clean_text(page.get_text("text"))
                # OCR fallback for scanned pages; Tesseract must be installed separately.
                if len(text) < 25:
                    try:
                        import pytesseract
                        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
                        from PIL import Image
                        import io
                        text = clean_text(pytesseract.image_to_string(Image.open(io.BytesIO(pix.tobytes("png")))))
                    except Exception:
                        pass
                pages.append((number, text))
    elif extension == ".docx":
        doc = DocxDocument(path)
        text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        for table in doc.tables:
            for row in table.rows:
                text += "\n" + " | ".join(cell.text.strip() for cell in row.cells)
        pages.append((None, clean_text(text)))
    elif extension == ".txt":
        pages.append((None, clean_text(path.read_text(encoding="utf-8", errors="ignore"))))
    else:
        raise HTTPException(400, "Supported formats: PDF, DOCX and TXT.")
    return [(page, text) for page, text in pages if text]

def split_into_chunks(text: str, size: int = 1100, overlap: int = 180):
    text = clean_text(text)
    result, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            boundary = text.rfind(" ", start + int(size * .65), end)
            if boundary > start: end = boundary
        piece = text[start:end].strip()
        if piece: result.append(piece)
        if end >= len(text): break
        start = max(end - overlap, start + 1)
    return result

def persist_document(doc_id, meta):
    with db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO documents VALUES (?,?,?,?,?,?,?)",
            (doc_id, meta["filename"], meta["stored_path"], meta["extension"],
             meta["size"], json.dumps(meta["pages"], ensure_ascii=False), meta["created_at"])
        )
        conn.execute("DELETE FROM chunks WHERE document_id=?", (doc_id,))
        for i, (page, text) in enumerate(meta["pages"]):
            for j, part in enumerate(split_into_chunks(text)):
                conn.execute(
                    "INSERT INTO chunks VALUES (?,?,?,?,?,?)",
                    (str(uuid4()), doc_id, meta["filename"], page, j, part)
                )

def load_persistent_documents():
    global documents, chunks, index_built, qdrant_ready, qdrant_error
    with db() as conn:
        rows = conn.execute("SELECT * FROM documents ORDER BY created_at").fetchall()
        chunk_rows = conn.execute("SELECT * FROM chunks ORDER BY document_id,chunk_index").fetchall()
    for row in rows:
        path = Path(row["stored_path"])
        if path.exists():
            documents[row["id"]] = {
                "filename": row["filename"], "stored_path": str(path),
                "extension": row["extension"], "size": row["size"],
                "pages": [(p[0], p[1]) for p in json.loads(row["pages_json"])],
                "created_at": row["created_at"]
            }
    chunks = [dict(r) for r in chunk_rows if r["document_id"] in documents]
    index_built = True
    if qdrant_ready:
        try:
            # Rebuild local vector collection on startup to keep SQLite as the source of truth.
            qdrant.delete_collection(COLLECTION)
            from qdrant_client.models import Distance, VectorParams
            qdrant.create_collection(collection_name=COLLECTION, vectors_config=VectorParams(size=384, distance=Distance.COSINE))
            add_chunks_to_qdrant(chunks)
        except Exception as exc:
            qdrant_ready = False
            qdrant_error = f"Index rebuild failed: {type(exc).__name__}: {str(exc)[:180]}"

def add_chunks_to_qdrant(items):
    if not qdrant_ready or not items: return
    from qdrant_client.models import PointStruct
    vectors = list(embedding_model.embed([x["text"] for x in items]))
    points = []
    for item, vector in zip(items, vectors):
        points.append(PointStruct(
            id=item.get("id") or str(uuid4()), vector=vector.tolist(),
            payload={k: item.get(k) for k in ("document_id","filename","page","chunk_index","text")}
        ))
    qdrant.upsert(collection_name=COLLECTION, points=points)

def rebuild_qdrant():
    global qdrant_ready, qdrant_error
    if not qdrant_ready: return
    try:
        qdrant.delete_collection(COLLECTION)
        from qdrant_client.models import Distance, VectorParams
        qdrant.create_collection(collection_name=COLLECTION, vectors_config=VectorParams(size=384, distance=Distance.COSINE))
        add_chunks_to_qdrant(chunks)
    except Exception as exc:
        qdrant_ready = False
        qdrant_error = f"{type(exc).__name__}: {str(exc)[:180]}"

def retrieve(question: str, user_id: str, top_k: int):
    allowed = [c for c in chunks if c["document_id"] in documents]
    if not allowed: return []
    if qdrant_ready:
        try:
            query_vector = list(embedding_model.query_embed(question))[0]
            hits = qdrant.query_points(collection_name=COLLECTION, query=query_vector, limit=min(top_k * 3, 30), with_payload=True).points
            result = []
            for hit in hits:
                p = hit.payload or {}
                if p.get("document_id") in documents:
                    result.append({**p, "score": float(hit.score)})
            if result: return result[:top_k]
        except Exception:
            pass
    corpus = [x["text"] for x in allowed]
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
    try:
        matrix = vectorizer.fit_transform(corpus + [question])
        scores = cosine_similarity(matrix[-1], matrix[:-1]).ravel()
    except ValueError:
        return []
    ranked = scores.argsort()[::-1][:top_k]
    return [{**allowed[int(i)], "score": float(scores[i])} for i in ranked if scores[i] > 0]

def selected_chunks(document_id=None):
    result = [c for c in chunks if not document_id or c["document_id"] == document_id]
    if document_id and document_id not in documents:
        raise HTTPException(404, "Document not found.")
    if not result: raise HTTPException(400, "Upload a readable document first.")
    return result

def sentence_records(items):
    records = []
    for item in items:
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])|\n+", item["text"]):
            sentence = sentence.strip(" \t-•")
            if len(sentence.split()) >= 7:
                records.append({"text": sentence, "filename": item["filename"], "page": item["page"], "document_id": item["document_id"]})
    return records

def rank_sentences(records, limit=8):
    if not records: return []
    try:
        matrix = TfidfVectorizer(stop_words="english", max_features=5000).fit_transform([r["text"] for r in records])
        importance = matrix.sum(axis=1).A1
        scores = [float(v) / max(len(records[i]["text"].split()) ** .35, 1) for i, v in enumerate(importance)]
        chosen = sorted(range(len(records)), key=lambda i: scores[i], reverse=True)[:limit]
        chosen.sort()
        return [records[i] for i in chosen]
    except ValueError:
        return records[:limit]

def source_context(matches):
    return "\n\n".join(f"Source: {m['filename']} | Page: {m.get('page') or 'Document'}\n{m['text']}" for m in matches)

@app.get("/api/health")
def health():
    return {
        "status": "ok", "documents": len(documents), "chunks": len(chunks),
        "retrieval": "qdrant" if qdrant_ready else "tfidf_fallback",
        "qdrant_ready": qdrant_ready, "qdrant_message": qdrant_error,
        "nvidia_configured": nvidia_client() is not None,
        "persistent_storage": True
    }

@app.post("/api/documents/upload")
async def upload_documents(files: List[UploadFile] = File(...), user=Depends(current_user)):
    uploaded = []
    for file in files:
        filename = Path(file.filename or "document").name
        ext = Path(filename).suffix.lower()
        if ext not in {".pdf", ".docx", ".txt"}:
            raise HTTPException(400, f"{filename}: unsupported format.")
        doc_id = str(uuid4())
        destination = UPLOAD_DIR / f"{doc_id}{ext}"
        try:
            with destination.open("wb") as buffer:
                shutil.copyfileobj(file.file, buffer)
            pages = extract_file(destination, ext)
            if not pages:
                destination.unlink(missing_ok=True)
                raise HTTPException(422, f"No readable text found in {filename}. For scanned PDFs install Tesseract OCR.")
            meta = {"filename": filename, "stored_path": str(destination), "extension": ext,
                    "pages": pages, "size": destination.stat().st_size,
                    "created_at": datetime.now(timezone.utc).isoformat()}
            documents[doc_id] = meta
            persist_document(doc_id, meta)
            uploaded.append({"id": doc_id, "filename": filename, "pages": len(pages),
                             "characters": sum(len(t) for _, t in pages), "size": meta["size"]})
        finally:
            await file.close()
    with db() as conn:
        rows = conn.execute("SELECT * FROM chunks ORDER BY document_id,chunk_index").fetchall()
    chunks[:] = [dict(r) for r in rows if r["document_id"] in documents]
    rebuild_qdrant()
    return {"message": "Document upload completed and saved.", "uploaded": uploaded}

@app.get("/api/documents")
def list_documents(user=Depends(current_user)):
    result = [{"id": doc_id, "filename": m["filename"], "pages": len(m["pages"]),
               "size": m["size"], "created_at": m["created_at"]}
              for doc_id, m in documents.items()]
    return {"documents": result, "total": len(result)}

@app.delete("/api/documents/{document_id}")
def delete_document(document_id: str, user=Depends(current_user)):
    meta = documents.pop(document_id, None)
    if not meta: raise HTTPException(404, "Document not found.")
    Path(meta["stored_path"]).unlink(missing_ok=True)
    with db() as conn:
        conn.execute("DELETE FROM chunks WHERE document_id=?", (document_id,))
        conn.execute("DELETE FROM documents WHERE id=?", (document_id,))
    chunks[:] = [c for c in chunks if c["document_id"] != document_id]
    rebuild_qdrant()
    return {"message": f"{meta['filename']} deleted permanently."}

@app.get("/api/documents/{document_id}/pages")
def document_pages(document_id: str, user=Depends(current_user)):
    if document_id not in documents: raise HTTPException(404, "Document not found.")
    meta = documents[document_id]
    return {"id": document_id, "filename": meta["filename"],
            "pages": [{"page": p, "text": t} for p, t in meta["pages"]]}


# ------------------------- Video learning module -------------------------
class VideoAskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    language: str = Field(default="English", pattern="^(English|Kannada|Hindi)$")

def get_video(video_id: str):
    with db() as conn:
        row = conn.execute("SELECT * FROM videos WHERE id=?", (video_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Video not found.")
    return dict(row)

@app.get("/api/videos")
def list_videos(user=Depends(current_user)):
    with db() as conn:
        rows = conn.execute("SELECT * FROM videos ORDER BY created_at DESC").fetchall()
    return {"videos": [{
        "id": r["id"], "filename": r["filename"], "size": r["size"],
        "duration": r["duration"], "status": r["status"],
        "segments": len(json.loads(r["transcript_json"] or "[]")),
        "created_at": r["created_at"], "url": f"/media/videos/{Path(r['stored_path']).name}"
    } for r in rows]}

@app.post("/api/videos/upload")
async def upload_video(file: UploadFile = File(...), user=Depends(current_user)):
    filename = Path(file.filename or "lecture.mp4").name
    ext = Path(filename).suffix.lower()
    if ext not in {".mp4", ".mov", ".m4v", ".webm", ".mkv"}:
        raise HTTPException(400, "Supported video formats: MP4, MOV, M4V, WEBM and MKV.")
    video_id = str(uuid4())
    destination = VIDEO_DIR / f"{video_id}{ext}"
    max_bytes = 500 * 1024 * 1024
    total = 0
    try:
        with destination.open("wb") as out:
            while True:
                block = await file.read(1024 * 1024)
                if not block:
                    break
                total += len(block)
                if total > max_bytes:
                    destination.unlink(missing_ok=True)
                    raise HTTPException(413, "Video is larger than the 500 MB upload limit.")
                out.write(block)
    finally:
        await file.close()
    if not total:
        destination.unlink(missing_ok=True)
        raise HTTPException(400, "The uploaded video is empty.")
    created = datetime.now(timezone.utc).isoformat()
    with db() as conn:
        conn.execute(
            "INSERT INTO videos(id,filename,stored_path,size,status,transcript_json,created_at) VALUES(?,?,?,?,?,?,?)",
            (video_id, filename, str(destination), total, "uploaded", "[]", created)
        )
    return {"id": video_id, "filename": filename, "size": total, "status": "uploaded",
            "url": f"/media/videos/{destination.name}",
            "message": "Video uploaded. Select Transcribe to extract its speech."}

@app.post("/api/videos/{video_id}/transcribe")
def transcribe_video(video_id: str, user=Depends(current_user)):
    video = get_video(video_id)
    video_path = Path(video["stored_path"])
    # Prefer a system FFmpeg install, but fall back to the FFmpeg binary
    # bundled by imageio-ffmpeg so Windows users do not need a separate PATH setup.
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        try:
            import imageio_ffmpeg
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            raise HTTPException(
                503,
                "FFmpeg is unavailable. Install the project requirements again "
                "(pip install -r requirements.txt) or install FFmpeg and add it to PATH."
            )
    audio_path = VIDEO_DIR / f"{video_id}.wav"
    try:
        proc = subprocess.run(
            [ffmpeg, "-y", "-i", str(video_path), "-vn", "-acodec", "pcm_s16le",
             "-ar", "16000", "-ac", "1", "-f", "wav", str(audio_path)],
            capture_output=True, text=True, timeout=60 * 60
        )
        if proc.returncode != 0:
            raise HTTPException(422, "Could not extract audio from this video. Check that the video file is valid and FFmpeg supports its codec.")
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            raise HTTPException(503, "Whisper is not installed yet. Run: pip install faster-whisper")
        if not audio_path.exists() or audio_path.stat().st_size < 44:
            raise HTTPException(422, "Audio extraction produced an empty or invalid WAV file.")
        model_name = os.getenv("WHISPER_MODEL", "small")
        try:
            model = WhisperModel(
                model_name,
                device=os.getenv("WHISPER_DEVICE", "cpu"),
                compute_type=os.getenv("WHISPER_COMPUTE_TYPE", "int8")
            )
        except Exception as exc:
            raise HTTPException(
                503,
                f"Could not load Whisper model '{model_name}'. Check internet access for the first model download and available disk space. Details: {str(exc)[:180]}"
            )
        segments_iter, info = model.transcribe(str(audio_path), beam_size=5, vad_filter=True)
        segments = []
        for seg in segments_iter:
            text_value = clean_text(seg.text)
            if text_value:
                segments.append({"start": round(float(seg.start), 2), "end": round(float(seg.end), 2), "text": text_value})
        if not segments:
            raise HTTPException(422, "No speech was detected in this video.")
        duration = float(getattr(info, "duration", 0) or (segments[-1]["end"] if segments else 0))
        with db() as conn:
            conn.execute("UPDATE videos SET duration=?, status='transcribed', transcript_json=? WHERE id=?",
                         (duration, json.dumps(segments, ensure_ascii=False), video_id))
        return {"id": video_id, "filename": video["filename"], "duration": duration,
                "language": getattr(info, "language", "unknown"), "segments": segments,
                "message": f"Transcription completed: {len(segments)} timestamped segments."}
    except HTTPException:
        raise
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Audio extraction took too long. Try a shorter video.")
    except Exception as exc:
        raise HTTPException(500, f"Video transcription failed ({type(exc).__name__}): {str(exc)[:220]}")
    finally:
        audio_path.unlink(missing_ok=True)

@app.get("/api/videos/{video_id}/transcript")
def video_transcript(video_id: str, user=Depends(current_user)):
    video = get_video(video_id)
    return {"id": video_id, "filename": video["filename"],
            "segments": json.loads(video["transcript_json"] or "[]"),
            "status": video["status"], "duration": video["duration"]}

@app.post("/api/videos/{video_id}/ask")
def ask_video(video_id: str, payload: VideoAskRequest, user=Depends(current_user)):
    video = get_video(video_id)
    segments = json.loads(video["transcript_json"] or "[]")
    if not segments:
        raise HTTPException(422, "Transcribe this video before asking questions.")
    texts = [x["text"] for x in segments]
    try:
        vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
        matrix = vectorizer.fit_transform(texts + [payload.question])
        scores = cosine_similarity(matrix[-1], matrix[:-1]).ravel()
        order = scores.argsort()[::-1][:5]
        matches = [{"start": segments[i]["start"], "end": segments[i]["end"],
                    "text": segments[i]["text"], "score": round(float(scores[i]), 4)} for i in order if scores[i] > 0]
    except ValueError:
        matches = []
    if not matches:
        return {"answer": "I couldn't find this information in the video's transcript. Try another question or check the transcript.", "found": False, "matches": []}
    context = "\n".join(f"[{m['start']:.1f}s–{m['end']:.1f}s] {m['text']}" for m in matches)
    prompt = f"""Answer only from this video transcript. If the transcript does not contain the answer, say so.
Reply in {payload.language}. Include the relevant timestamp(s) in your answer.
VIDEO: {video['filename']}
TRANSCRIPT EXCERPTS:
{context}
QUESTION: {payload.question}"""
    generated = call_nvidia(prompt)
    answer = generated or ("Relevant transcript excerpts:\n" + "\n".join(f"{m['start']:.1f}s: {m['text']}" for m in matches))
    return {"answer": answer, "found": True, "matches": matches, "answer_mode": "nvidia_grounded" if generated else "transcript_fallback"}

@app.post("/api/videos/{video_id}/summarize")
def summarize_video(video_id: str, user=Depends(current_user)):
    video = get_video(video_id)
    segments = json.loads(video["transcript_json"] or "[]")
    if not segments:
        raise HTTPException(422, "Transcribe this video before generating a summary.")
    transcript = "\n".join(f"[{x['start']:.1f}s] {x['text']}" for x in segments)
    summary = call_nvidia("Create clear study notes and a concise summary using only this video transcript. Preserve important timestamps.\n\n" + transcript[:30000], max_tokens=2500)
    if not summary:
        summary = "\n".join(f"• [{x['start']:.1f}s] {x['text']}" for x in segments[:30])
    return {"summary": summary, "method": "NVIDIA transcript-grounded summary" if nvidia_client() else "Transcript extractive fallback"}


@app.post("/api/videos/{video_id}/quiz")
def video_quiz(video_id: str, user=Depends(current_user)):
    video = get_video(video_id)
    segments = json.loads(video["transcript_json"] or "[]")
    if not segments:
        raise HTTPException(422, "Transcribe this video before generating a quiz.")
    transcript = "\n".join(x["text"] for x in segments)
    generated = call_nvidia(
        "Create 8 multiple-choice study questions from ONLY this video transcript. "
        "For each question provide A-D options, the correct answer, and a short explanation. "
        "Do not add outside facts.\n\n" + transcript[:24000], max_tokens=3000
    )
    if generated:
        return {"quiz": generated, "method": "NVIDIA transcript-grounded quiz"}

    # Local fallback: build questions from exact transcript sentences when the
    # NVIDIA key, model, quota, or network is unavailable.
    candidates = [clean_text(x["text"]) for x in segments if len(clean_text(x["text"])) >= 35]
    quiz_items = []
    for index, sentence in enumerate(candidates[:8], start=1):
        distractors = [clean_text(x["text"]) for x in candidates if clean_text(x["text"]) != sentence]
        options = [sentence]
        for distractor in distractors:
            if len(options) == 4:
                break
            options.append(distractor)
        while len(options) < 4:
            options.append("This point is not stated in the video transcript.")
        quiz_items.append(
            f"{index}. Which statement is directly supported by the video?\n"
            + "\n".join(f"   {letter}. {option}" for letter, option in zip("ABCD", options))
            + "\n   Correct answer: A\n   Explanation: This answer is taken directly from the video transcript."
        )
    if not quiz_items:
        raise HTTPException(422, "The transcript is too short to create a quiz. Transcribe a longer video with clear speech.")
    return {"quiz": "\n\n".join(quiz_items), "method": "Local transcript-based quiz (NVIDIA unavailable)"}


@app.delete("/api/videos/{video_id}")
def delete_video(video_id: str, user=Depends(current_user)):
    video = get_video(video_id)
    Path(video["stored_path"]).unlink(missing_ok=True)
    with db() as conn:
        conn.execute("DELETE FROM videos WHERE id=?", (video_id,))
    return {"message": f"{video['filename']} deleted."}


@app.post("/api/ask")
def ask(payload: AskRequest, user=Depends(current_user)):
    matches = retrieve(payload.question.strip(), user["id"], payload.top_k)
    if not matches:
        answer = "I couldn't find a relevant passage in your uploaded documents. Try another wording or upload a document containing this topic."
        result = {"answer": answer, "found": False, "matches": [], "answer_mode": "no_match"}
    else:
        context = source_context(matches)
        try:
            prompt = f"""Answer using ONLY the supplied document context. If it does not contain the answer, say so clearly. Never invent facts.
Reply in {payload.language}. Format: {payload.answer_format}. Use clear exam-ready headings and points when appropriate.
For mark-based answers, scale the detail to the requested marks. Cite source filenames and page numbers in the answer where useful.

DOCUMENT CONTEXT:
{context}

QUESTION: {payload.question}"""
            answer = call_nvidia(prompt)
            mode = "nvidia_grounded" if answer else "extractive_fallback"
            if not answer:
                answer = (
                    "AI-generated answer is currently unavailable. Here is the closest "
                    "passage retrieved from your uploaded document:\n\n"
                    f"{matches[0]['text']}\n\n"
                    "Check backend/.env and /api/ai/status to verify your NVIDIA API key "
                    "and selected model."
                )
            result = {"answer": answer, "found": True, "matches": [
                {"filename": m["filename"], "page": m.get("page"), "score": round(m["score"], 4), "excerpt": m["text"]}
                for m in matches
            ], "answer_mode": mode, "language": payload.language, "answer_format": payload.answer_format}
        except Exception as exc:
            safe = str(exc).replace(os.getenv("NVIDIA_API_KEY", "__NO_KEY__"), "[hidden]")[:300]
            raise HTTPException(502, f"NVIDIA API error ({type(exc).__name__}): {safe}. Check API key, model and internet.")
    with db() as conn:
        conn.execute("INSERT INTO question_history(question,answer,found,language,answer_format,created_at) VALUES (?,?,?,?,?,?)",
                     (payload.question, result["answer"], int(result["found"]), payload.language, payload.answer_format, datetime.now(timezone.utc).isoformat()))
    return result

@app.get("/api/history")
def get_history():
    with db() as conn:
        rows = conn.execute("SELECT * FROM question_history ORDER BY id DESC LIMIT 50").fetchall()
    return {"history": [dict(r) for r in rows]}

@app.delete("/api/history")
def clear_history():
    with db() as conn:
        conn.execute("DELETE FROM question_history")
    return {"message": "Question history cleared."}

@app.post("/api/study/summarize")
def study_summarize(payload: StudyRequest, user=Depends(current_user)):
    records = rank_sentences(sentence_records(selected_chunks(payload.document_id)), payload.limit)
    if not records: raise HTTPException(422, "Not enough readable text to summarize.")
    prompt = "Create clear, structured study notes using only this source text. Keep all facts grounded. Add headings and bullet points.\n\n" + "\n".join(x["text"] for x in records)
    generated = call_nvidia(prompt)
    summary = generated or "\n\n".join(x["text"] for x in records)
    return {"summary": summary, "method": "NVIDIA-generated grounded notes" if generated else "Extractive TF-IDF summary fallback",
            "sources": [{"filename": x["filename"], "page": x["page"]} for x in records]}

@app.post("/api/study/important-questions")
def study_important_questions(payload: StudyRequest, user=Depends(current_user)):
    records = rank_sentences(sentence_records(selected_chunks(payload.document_id)), payload.limit)
    if not records: raise HTTPException(422, "Not enough readable text to create questions.")
    context = "\n".join(f"{r['filename']} page {r['page']}: {r['text']}" for r in records)
    generated = call_nvidia(f"Create {payload.limit} important exam questions based only on this document. Return numbered questions, no answers. Do not add outside topics.\n\n{context}")
    if generated: return {"questions_text": generated, "method": "NVIDIA-generated questions grounded in document", "sources": [{"filename": x["filename"], "page": x["page"]} for x in records]}
    questions = [{"question": f"Explain this concept: {r['text'][:100]}", "context": r["text"], "filename": r["filename"], "page": r["page"]} for r in records]
    return {"questions": questions, "method": "Source-derived revision questions"}

@app.post("/api/study/flashcards")
def study_flashcards(payload: StudyRequest, user=Depends(current_user)):
    records = rank_sentences(sentence_records(selected_chunks(payload.document_id)), payload.limit)
    cards = []
    for item in records:
        sentence = item["text"]
        match = re.match(r"^(.{2,90}?)\s+(?:is|are|refers to|means|is defined as)\s+(.+)$", sentence, re.I)
        cards.append({"front": f"What is {match.group(1).strip()}?" if match else "Explain this key point.",
                      "back": match.group(2).strip() if match else sentence,
                      "filename": item["filename"], "page": item["page"]})
    return {"flashcards": cards, "method": "Flashcards extracted from uploaded source text."}

@app.post("/api/study/quiz")
def study_quiz(payload: StudyRequest, user=Depends(current_user)):
    records = rank_sentences(sentence_records(selected_chunks(payload.document_id)), payload.limit)
    if not records: raise HTTPException(422, "Not enough readable text to create a quiz.")
    prompt = f"""Create {min(payload.limit, 15)} multiple-choice questions from ONLY the supplied text.
Return valid JSON array. Each object: question, options (exactly 4 strings), answer (one exact option), explanation.
Do not invent facts. TEXT:\n""" + "\n".join(x["text"] for x in records)
    generated = call_nvidia(prompt, max_tokens=2400)
    if generated:
        try:
            raw = generated[generated.find("["):generated.rfind("]")+1]
            questions = json.loads(raw)
            questions = [q for q in questions if isinstance(q.get("options"), list) and len(q["options"]) == 4 and q.get("answer") in q["options"]]
            if questions: return {"questions": questions, "method": "NVIDIA-generated source-grounded quiz"}
        except Exception:
            pass
    questions = []
    for i, item in enumerate(records[:10]):
        questions.append({"question": "Which statement is supported by the uploaded document?",
                          "options": [item["text"], "This is not stated in the document.", "The document states the opposite.", "None of these statements is supported."],
                          "answer": item["text"], "explanation": "This option is copied from the source passage.",
                          "filename": item["filename"], "page": item["page"]})
    return {"questions": questions, "method": "Source-based quiz fallback"}

@app.post("/api/study/question-paper")
def question_paper(payload: GenerateRequest, user=Depends(current_user)):
    items = selected_chunks(payload.document_id)
    context = source_context([{"filename": x["filename"], "page": x["page"], "text": x["text"]} for x in items[:30]])
    prompt = f"""Create a balanced exam question paper using ONLY this document. Language: {payload.language}. Create {payload.count} questions with a mix of short and long questions. Give each question marks (between 2 and 10), include section headings and total marks. Do not provide answers. Return readable formatted text.\n\nSOURCE:\n{context}"""
    generated = call_nvidia(prompt, max_tokens=2600)
    if generated: return {"paper": generated, "method": "NVIDIA-generated document-grounded question paper"}
    recs = rank_sentences(sentence_records(items), payload.count)
    questions = "\n".join(f"{i+1}. Explain: {r['text'][:140]} ({payload.marks} marks)" for i, r in enumerate(recs))
    return {"paper": f"QUESTION PAPER\n\n{questions}\n\nNote: Add NVIDIA_API_KEY for richer question generation.", "method": "Source-derived fallback"}

@app.post("/api/mock-exam/create")
def create_mock_exam(payload: GenerateRequest, user=Depends(current_user)):
    items = selected_chunks(payload.document_id)
    context = source_context([{"filename": x["filename"], "page": x["page"], "text": x["text"]} for x in items[:25]])
    prompt = f"""Create {payload.count} multiple-choice exam questions from ONLY this document. Return valid JSON array; each item has question, options (4 strings), answer (exact option), explanation. Do not invent facts.\n\n{context}"""
    generated = call_nvidia(prompt, max_tokens=2800)
    questions = []
    if generated:
        try:
            raw = generated[generated.find("["):generated.rfind("]")+1]
            questions = json.loads(raw)
            questions = [q for q in questions if isinstance(q.get("options"), list) and len(q["options"]) == 4 and q.get("answer") in q["options"]]
        except Exception: questions = []
    if not questions:
        recs = rank_sentences(sentence_records(items), payload.count)
        for r in recs:
            questions.append({"question": "Choose the statement supported by the uploaded document.", "options": [r["text"], "Not stated in the document.", "Opposite of the document.", "None of the above."], "answer": r["text"], "explanation": f"Source: {r['filename']} page {r['page'] or 'N/A'}"})
    exam_id = str(uuid4())
    title = "DocuMind Mock Exam"
    with db() as conn:
        conn.execute("INSERT INTO mock_exams VALUES (?,?,?,?)", (exam_id, title, json.dumps(questions, ensure_ascii=False), datetime.now(timezone.utc).isoformat()))
    public_questions = [{k:v for k,v in q.items() if k not in ("answer","explanation")} for q in questions]
    return {"exam_id": exam_id, "title": title, "questions": public_questions, "total": len(questions)}

@app.post("/api/mock-exam/submit")
def submit_mock_exam(payload: MockSubmit):
    with db() as conn:
        row = conn.execute("SELECT questions_json FROM mock_exams WHERE id=?", (payload.exam_id,)).fetchone()
    if not row: raise HTTPException(404, "Mock exam not found.")
    questions = json.loads(row["questions_json"])
    review, score = [], 0
    for i, q in enumerate(questions):
        selected = payload.answers.get(str(i))
        correct = selected == q["answer"]
        score += int(correct)
        review.append({"question": q["question"], "selected": selected, "answer": q["answer"],
                       "correct": correct, "explanation": q.get("explanation", "")})
    with db() as conn:
        conn.execute("INSERT INTO mock_results(exam_id,score,total,answers_json,created_at) VALUES (?,?,?,?,?)",
                     (payload.exam_id, score, len(questions), json.dumps(payload.answers), datetime.now(timezone.utc).isoformat()))
    return {"score": score, "total": len(questions), "percentage": round(score/len(questions)*100) if questions else 0, "review": review}

@app.get("/api/analytics")
def analytics():
    with db() as conn:
        qcount = conn.execute("SELECT COUNT(*) n FROM question_history").fetchone()["n"]
        exams = conn.execute("SELECT score,total,created_at FROM mock_results ORDER BY id DESC LIMIT 20").fetchall()
        docs = conn.execute("SELECT COUNT(*) n FROM documents").fetchone()["n"]
        tasks = conn.execute("SELECT COUNT(*) n, SUM(done) d FROM planner_tasks").fetchone()
    return {"documents": docs, "questions_asked": qcount, "mock_exams_taken": len(exams),
            "average_mock_percentage": round(sum((r["score"]/r["total"]*100) for r in exams if r["total"])/max(1,len([r for r in exams if r["total"]])), 1),
            "planner_tasks": tasks["n"] or 0, "completed_tasks": tasks["d"] or 0,
            "mock_history": [{"score":r["score"],"total":r["total"],"percentage":round(r["score"]/r["total"]*100) if r["total"] else 0,"date":r["created_at"]} for r in exams]}

@app.get("/api/knowledge-graph")
def knowledge_graph(document_id: Optional[str] = None):
    items = selected_chunks(document_id) if chunks else []
    terms = {}
    for item in items:
        for word in re.findall(r"\b[A-Z][a-zA-Z0-9-]{3,}\b", item["text"]):
            terms[word] = terms.get(word, 0) + 1
    top = sorted(terms.items(), key=lambda x: x[1], reverse=True)[:18]
    nodes = [{"id": w, "label": w, "weight": count} for w, count in top]
    edges = []
    for item in items:
        present = [w for w, _ in top if re.search(rf"\b{re.escape(w)}\b", item["text"])]
        for i in range(min(len(present), 6)):
            for other in present[i+1:6]:
                edges.append({"source": present[i], "target": other})
    unique = {(e["source"],e["target"]) for e in edges}
    return {"nodes": nodes, "edges": [{"source":a,"target":b} for a,b in list(unique)[:50]],
            "method": "Co-occurrence concept map from extracted document terms; not a verified ontology."}

@app.get("/api/tasks")
def list_tasks():
    with db() as conn:
        rows = conn.execute("SELECT * FROM planner_tasks ORDER BY created_at DESC").fetchall()
    return {"tasks": [dict(r) for r in rows]}

@app.post("/api/tasks")
def create_task(payload: TaskPayload):
    task_id = str(uuid4())
    with db() as conn:
        conn.execute("INSERT INTO planner_tasks VALUES (?,?,0,?)", (task_id, payload.text.strip(), datetime.now(timezone.utc).isoformat()))
    return {"id": task_id, "text": payload.text.strip(), "done": False}

@app.patch("/api/tasks/{task_id}")
def toggle_task(task_id: str):
    with db() as conn:
        row = conn.execute("SELECT done FROM planner_tasks WHERE id=?", (task_id,)).fetchone()
        if not row: raise HTTPException(404, "Task not found.")
        done = 0 if row["done"] else 1
        conn.execute("UPDATE planner_tasks SET done=? WHERE id=?", (done, task_id))
    return {"id": task_id, "done": bool(done)}

@app.delete("/api/tasks/{task_id}")
def delete_task(task_id: str):
    with db() as conn:
        conn.execute("DELETE FROM planner_tasks WHERE id=?", (task_id,))
    return {"message": "Task deleted."}

@app.on_event("startup")
def startup_restore():
    load_persistent_documents()


# Serve locally uploaded videos to the React video player.
from fastapi.staticfiles import StaticFiles
app.mount("/media/videos", StaticFiles(directory=str(VIDEO_DIR)), name="video-media")
