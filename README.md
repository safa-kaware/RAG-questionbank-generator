# DocuMind AI

An AI study assistant that turns your own notes (PDF, PPTX, DOCX, TXT) into **cited answers**, an **exam question bank**, **quizzes**, and **flashcards**, with analytics that show which topics you are weakest in.

**Live demo:** https://YOUR-SITE.vercel.app (free hosting, so the first load may take about a minute while the server wakes up; access key available on request)

![Dashboard](docs/screenshots/dashboard.png)

## Two ways to run it

| | Local mode (default) | Cloud demo mode |
|---|---|---|
| Language model | Ollama (`qwen2.5:3b`), fully offline | Groq free API (`openai/gpt-oss-20b`) |
| Retrieval | Semantic search: `nomic-embed-text` embeddings + ChromaDB | Keyword search (BM25) in SQLite |
| Privacy | Documents never leave your machine | Text is sent to Groq to generate answers |
| Hosting | Your computer | Vercel (website) + Render (API), both free |

The mode is one setting: `LLM_PROVIDER=ollama` or `groq`.

## Features

**AI Document Assistant (RAG)**
- Drag-and-drop upload with validation, duplicate detection, and live processing status
- Answers grounded in your documents, with citations (document, page or slide) and expandable source snippets
- Multi-document search, follow-up questions, conversation history
- If the answer isn't in your documents, it says so instead of inventing one

**Intelligent Question Bank**
- MCQs, short answer, long answer (10 points with examples), true/false, fill-in-the-blanks, important questions, flashcards
- Choose document, topic, difficulty, and count; save, filter, search, regenerate, delete
- Interactive quizzes with review marking, scoring, explanations, and stored attempts
- Flashcards per document with understood / needs-revision tracking
- **Weak-topic analytics** with one-click practice quizzes for weak areas

## Architecture

```
React + Vite + Tailwind ──▶ FastAPI ──▶ Ollama (local)  or  Groq API (cloud demo)
                               │
                     ┌─────────┴─────────┐
                  SQLite          ChromaDB (local) / SQLite keyword index (cloud)
```

**Pipeline:** extract text with page/slide numbers → sentence-aware chunking → index (embeddings or keywords) → retrieval with a relevance threshold → grounded prompt → answer with citations.

## Run it locally (Windows)

**Prerequisites:** Python 3.10-3.12, Node.js 18+, [Ollama](https://ollama.com/download)

```powershell
ollama pull qwen2.5:3b
ollama pull nomic-embed-text

cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env

cd ..\frontend
npm install
npm run build

cd ..\backend
uvicorn app.main:app --port 8000
```
Open **http://localhost:8000**. For development, run `npm run dev` in `frontend` (port 5173) next to the backend.

Verify the models with `python check_ollama.py` (local) or `python check_groq.py` (cloud mode), and run the API test with `python test_phase3c.py`.

## Deploying the free cloud demo

- **Backend (Render):** root directory `backend`, build `pip install -r requirements-cloud.txt`, start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Environment variables:** `LLM_PROVIDER=groq`, `GROQ_API_KEY`, `LLM_MODEL=openai/gpt-oss-20b`, `VECTOR_BACKEND=sqlite`, `SEED_SAMPLE=true`, `ACCESS_PASSWORD`, `MAX_UPLOAD_MB=5`, `CORS_ORIGINS=<your website address>`
- **Website (Vercel):** root directory `frontend`, environment variable `VITE_API_URL=<your Render address>`

## Design decisions

- **Local-first:** privacy, no API costs, works offline. The cloud mode exists only so the project can be tried from a link.
- **Grounded answers:** a relevance threshold plus a strict prompt keeps answers inside the uploaded material.
- **Reliable generation from small models:** small batches, strict JSON validation, duplicate removal, shuffled MCQ options, and recovery from truncated output.
- **Free-tier realism:** retries on rate limits, a sample document loaded on every wake-up, and a shared access key.

## Limitations

- Scanned (image-only) PDFs aren't supported (no OCR); old `.ppt` / `.doc` files must be re-saved as `.pptx` / `.docx`
- Keyword search in cloud mode matches words, not meaning, so heavily reworded questions can find less
- The free cloud server sleeps when idle and clears its data when it does; the demo is a shared workspace, so don't upload personal files
- Free API tiers have daily limits; generated questions should be reviewed before use
- Single-user design with a shared access key, no per-user accounts

## Project structure

```
backend/app/   routers/ (API endpoints)   services/ (parsing, chunking, retrieval, generation)
frontend/src/  pages/   components/   lib/
```