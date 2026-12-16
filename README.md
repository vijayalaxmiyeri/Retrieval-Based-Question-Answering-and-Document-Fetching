Retrieval-Based Question Answering and Document Fetching System

# DocuMind – Advanced AI Document Study Assistant

A no-login local study workspace built with React + Three.js + FastAPI. Upload PDF, DOCX and TXT files, ask questions with source passages, and create study resources.

## Included features

- No-login dashboard; opens directly into the workspace.
- Multi-file PDF, DOCX and TXT upload, document list and delete.
- Video upload (MP4, MOV, M4V, WEBM and MKV; up to 500 MB) with an in-dashboard player.
- Video audio extraction with FFmpeg and timestamped speech transcription with faster-whisper.
- Ask questions about a selected video using transcript retrieval and NVIDIA-grounded answers with timestamp references.
- Video summaries and transcript-based practice quiz generation.
- Video summary and quiz endpoints now fall back to transcript-based study content if NVIDIA is not configured or its request fails; a valid NVIDIA key is needed only for generated AI wording.
- Persistent document library and extracted text in SQLite.
- Qdrant local vector database with BAAI/bge-small-en-v1.5 embeddings when the model can be installed/downloaded.
- TF-IDF retrieval fallback if Qdrant or the embedding model is unavailable.
- Source-grounded RAG answers with document/page references.
- NVIDIA API integration using the OpenAI-compatible NVIDIA endpoint.
- Answer formats: simple explanation, 2, 3, 4, 5, 6, 8 and 10 marks.
- English, Kannada and Hindi answer-language selection.
- Voice question input and read-aloud answer (browser support required).
- AI/extractive summaries, important questions, flashcards and quizzes.
- Question-paper generator and mock examination with scoring and answer review.
- Extracted PDF page reader. OCR fallback for scanned PDF pages when Tesseract OCR is installed.
- Persistent question history and study planner tasks.
- Learning analytics and a document-term co-occurrence knowledge graph.
- FastAPI health endpoint and interactive API docs.

## First-time setup (Windows)

### 1. Add your NVIDIA API key

1. Open the `backend` folder.
2. Open the included `backend/.env` file (it already contains the required settings).
3. Replace only this value:

   `NVIDIA_API_KEY=PASTE_YOUR_NVIDIA_API_KEY_HERE`

4. Save the file. Keep the key private; do not upload `.env` or share screenshots containing it. The supplied `.env` has a placeholder, not an API key. Generate a new key if an earlier key was exposed.

The configured NVIDIA chat model is `nvidia/nemotron-3.5-bolt-e4b`, listed in NVIDIA's current hosted model catalog. Model access can vary by account and endpoint availability. If this model is not enabled for your NVIDIA API key, choose another active chat-completion model from the NVIDIA API catalog and update `NVIDIA_MODEL` in `backend/.env`. Check the safe configuration summary at http://127.0.0.1:8000/api/ai/status.

The ZIP intentionally does not contain a real API key. Replace the placeholder with your own NVIDIA API key. Never share your real `.env` file or API key.

### Video feature setup (one time)

The video upload/player works with the backend. To transcribe speech from uploaded videos, install FFmpeg on Windows and make sure `ffmpeg.exe` is on PATH. Open a new terminal and verify:

```powershell
ffmpeg -version
```

The Python dependency `faster-whisper` is included in `requirements.txt`. Its `small` speech model downloads the first time you transcribe a video and needs internet access for that first download. The default transcription settings use CPU and int8 to avoid requiring a GPU. You can change `WHISPER_MODEL`, `WHISPER_DEVICE` and `WHISPER_COMPUTE_TYPE` in `backend/.env`.

### 2. Start the backend

Double-click `backend/run_backend.bat`, or open a VS Code terminal and run:

```powershell
cd Document_QA_System\backend
py -m venv venv
.\venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Backend:
- API: http://127.0.0.1:8000
- API documentation: http://127.0.0.1:8000/docs
- Health check: http://127.0.0.1:8000/api/health

### 3. Start the frontend in a second terminal

Double-click `frontend/run_frontend.bat`, or run:

```powershell
cd Document_QA_System\frontend
npm install
npm run dev
```

Open http://localhost:5173

## Important first-run notes

- Qdrant/fastembed may download the embedding model on the first backend launch. This needs an internet connection and can take time. If Qdrant cannot initialize, the API reports `tfidf_fallback` and document search continues using TF-IDF.
- NVIDIA-generated answers, notes and question papers require a valid NVIDIA API key and internet connection. If no key is configured, basic extractive/source-based fallbacks are used.
- OCR for scanned/image-only PDF pages requires the Tesseract OCR application installed on Windows and available on PATH. Ordinary text-based PDFs do not need Tesseract.
- Browser voice input is best supported in Chrome or Edge on localhost.
- Local files and data are stored in `backend/uploads`, `backend/documind.sqlite3` and `backend/qdrant_data`. Back up these folders if you need to preserve your library. Do not delete them while using the project.

## Troubleshooting

- **Frontend says backend is disconnected:** start the backend first and confirm http://127.0.0.1:8000/api/health opens.
- **Port 8000 is already in use:** stop the other backend window or close the process using port 8000.
- **Frontend does not open:** use Node.js LTS, then run `npm install` inside `frontend` and `npm run dev`.
- **NVIDIA 401/403:** check that the key is valid and has access to the selected model.
- **NVIDIA 404/model error:** confirm the model name in `backend/.env` is currently available to your NVIDIA account.
- **Qdrant unavailable:** check the backend health response. TF-IDF fallback keeps the basic RAG search available.
- **Scanned PDF has no text:** install Tesseract OCR, restart the backend and upload the PDF again.\n- **Video transcription says FFmpeg missing:** install FFmpeg, add its `bin` folder to Windows PATH, then close and reopen VS Code/terminal.\n- **Video transcription says faster-whisper missing:** activate the backend virtual environment and run `pip install faster-whisper`.\n- **First video transcription is slow:** the Whisper model may be downloading; keep the backend terminal open and wait for it to finish.

## Architecture

- Frontend: React, Vite, Three.js, Lucide icons.
- Backend: FastAPI, PyMuPDF, python-docx, scikit-learn.
- Vector retrieval: Qdrant local + FastEmbed (optional runtime fallback to TF-IDF).
- Persistent data: SQLite + local uploaded files.
- LLM: NVIDIA API through the OpenAI-compatible client.

## Further future enhancements

Possible next upgrades after testing this build: PDF annotation/highlighting, export notes and question papers to PDF/DOCX, spaced-repetition scheduling, adaptive difficulty, multilingual OCR, image/table understanding, citations with clickable page navigation, local/offline LLM mode, calendar reminders, teacher/admin analytics, and optional cloud backup. These are not represented as completed features in this build.


## Video transcription troubleshooting

The video player and upload endpoints run on the FastAPI backend at `http://127.0.0.1:8000`.
Video transcription extracts mono 16 kHz WAV audio and then uses `faster-whisper`.
The backend now uses a system FFmpeg when available, or the bundled `imageio-ffmpeg`
binary installed from `requirements.txt` as a fallback.

After updating this project, activate the backend virtual environment and run:

```bat
python -m pip install -r requirements.txt
```

Restart the backend. The first transcription may download the Whisper model
(configured by `WHISPER_MODEL`, default `small`), so keep internet access enabled
until that first download completes. For a quicker first test, set
`WHISPER_MODEL=base` in the backend `.env` file.


## Fix for video transcription: metadata_errors TypeError

If transcription reports `open() got an unexpected keyword argument 'metadata_errors'`,
the installed PyAV (`av`) package is too old for the `faster-whisper` audio decoder.
This project now explicitly requires `av>=12.0.0`.

In the activated backend virtual environment, run:

```powershell
python -m pip uninstall -y av
python -m pip install --no-cache-dir "av>=12.0.0"
python -m pip install -r requirements.txt
```

Restart Uvicorn after installation, then retry **Transcribe video**.
