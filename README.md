# DocuMind AI

A fully local AI study assistant. Upload your notes (PDF, PPTX, DOCX, TXT), ask questions and get **cited answers**, then turn the same material into an **exam question bank**, quizzes, and flashcards. No cloud APIs, no paid services: everything runs on your own machine with [Ollama](https://ollama.com).

![Dashboard](docs/screenshots/dashboard.png)

## Features

**AI Document Assistant (RAG)**
- Drag-and-drop upload with validation, duplicate detection, and live processing status
- Answers are grounded in your documents, with citations (document, page or slide) and expandable source snippets
- Multi-document search, follow-up questions, conversation history
- If the answer isn't in your documents, it says so instead of inventing one

**Intelligent Question Bank**
- MCQs, short answer, long answer, true/false, fill-in-the-blanks, important questions, flashcards
- Choose document, topic, difficulty, and count; long and important answers include 10 points with examples
- Save, filter, search, regenerate, and delete questions
- Interactive quizzes with review marking, scoring, explanations, and stored attempts
- Flashcards with understood / needs-revision tracking
- **Weak-topic analytics**: accuracy per topic and one-click practice quizzes for weak areas

## Architecture

```
React + Vite + Tailwind  ──▶  FastAPI  ──▶  Ollama (qwen2.5:3b + nomic-embed-text)
                                 │
                       ┌─────────┴─────────┐
                    SQLite             ChromaDB
              (docs, chats, quizzes)   (vector chunks)
```

**Pipeline:** extract text with page/slide numbers → sentence-aware chunking → embeddings → ChromaDB → retrieval with a relevance threshold → grounded prompt → answer with citations.

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 18, Vite, Tailwind CSS, Framer Motion, Lucide |
| Backend | Python, FastAPI, SQLite |
| AI | Ollama, `qwen2.5:3b`, `nomic-embed-text`, ChromaDB |
| Parsing | PyMuPDF, python-pptx, python-docx |

## Setup (Windows)

**Prerequisites:** Python 3.10-3.12, Node.js 18+, [Ollama](https://ollama.com/download)

```powershell
# 1. Models
ollama pull qwen2.5:3b
ollama pull nomic-embed-text

# 2. Backend
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env

# 3. Frontend (build once)
cd ..\frontend
npm install
npm run build

# 4. Run everything on one port
cd ..\backend
uvicorn app.main:app --port 8000
```

Open **http://localhost:8000**. For development, run `npm run dev` in `frontend` (port 5173) alongside the backend.

Verify the models independently with `python check_ollama.py`, and run the end-to-end API test with `python test_phase3c.py`.

## Design decisions

- **Local-first:** privacy, no API costs, works offline.
- **Model choice:** `qwen2.5:3b` fits a 3 GB GPU / 8 GB RAM laptop and follows JSON instructions well. Models are configurable in `backend/.env` or on the Settings page.
- **Grounding:** a relevance threshold plus a strict prompt keeps answers inside the uploaded material.
- **Reliable generation from a small model:** small batches, strict JSON validation, duplicate removal, shuffled MCQ options, and recovery from truncated output.
- **Embeddings on CPU** keep GPU memory free for the language model.

## Limitations

- Scanned (image-only) PDFs aren't supported because there's no OCR.
- Old `.ppt` / `.doc` files must be re-saved as `.pptx` / `.docx`.
- A 3B model is slower and less accurate than large cloud models; generated questions should be reviewed before use.
- No authentication, since it is designed as a single-user local app.

## Project structure

```
backend/app/   routers/ (API endpoints)  services/ (parsing, chunking, RAG, generation)
frontend/src/  pages/  components/  lib/
```