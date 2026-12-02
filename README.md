<div align="center">

# 🧠 DocuMind AI

### A RAG-based study assistant that turns your own notes into cited answers, exam questions, quizzes and flashcards.

![RAG](https://img.shields.io/badge/RAG-Retrieval--Augmented%20Generation-5b5be6?style=for-the-badge)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-20232a?style=for-the-badge&logo=react&logoColor=61dafb)
![Ollama](https://img.shields.io/badge/Ollama-Local%20LLM-000000?style=for-the-badge)
![Groq](https://img.shields.io/badge/Groq-Cloud%20Demo-f55036?style=for-the-badge)

**[🚀 Live Demo]([https://YOUR-SITE.vercel.app](https://frontend-emrc.vercel.app/))**

<sub>The demo runs on free hosting, so the first load can take about a minute while the server wakes up.</sub>

</div>

---

## ✨ What it does

Upload your lecture notes (**PDF, PPTX, DOCX, TXT**) and DocuMind AI builds a retrieval pipeline over them. Everything it says is grounded in **your** material:

- 💬 **Ask questions** and get answers with citations (document, page or slide number) and expandable source snippets
- 📝 **Generate an exam question bank** from the same documents
- 🎯 **Take quizzes**, review your answers and track your scores
- 🃏 **Study with flashcards** and mark them understood or needs revision
- 📊 **See your weak topics** and start a practice quiz for them in one click

> If the answer is not in your documents, DocuMind AI says so instead of inventing one.

---

## 🔍 The RAG pipeline

This is the core of the project. Every answer and every generated question goes through the same pipeline:

```mermaid
flowchart LR
    A[Upload<br/>PDF · PPTX · DOCX · TXT] --> B[Extract text<br/>with page / slide numbers]
    B --> C[Sentence-aware<br/>chunking]
    C --> D[(Index<br/>embeddings or keywords)]
    Q[Your question] --> E[Retrieve top chunks]
    D --> E
    E --> F{Relevance<br/>threshold}
    F -- relevant --> G[Grounded prompt<br/>+ retrieved context]
    F -- not relevant --> H["'Not found in your documents'"]
    G --> I[LLM<br/>Ollama or Groq]
    I --> J[Answer with citations]
```

| Stage | What happens |
|---|---|
| **1. Extraction** | Text is pulled from each file and tagged with its page or slide number so citations stay accurate |
| **2. Chunking** | Text is split on sentence boundaries, so no chunk cuts a sentence in half |
| **3. Indexing** | Local mode: `nomic-embed-text` embeddings stored in ChromaDB. Cloud mode: a BM25 keyword index in SQLite |
| **4. Retrieval** | The most relevant chunks are fetched across one or many documents |
| **5. Relevance threshold** | Weak matches are dropped. If nothing relevant is left, the app answers "not found" instead of guessing |
| **6. Grounded generation** | A strict prompt tells the LLM to answer only from the retrieved context and to cite its sources |

---

## 🧩 Intelligent Question Bank

- **7 question types:** MCQs, short answer, long answer (10 points with examples), true/false, fill-in-the-blanks, important questions and flashcards
- Choose the **document, topic, difficulty and count**
- Save, filter, search, regenerate and delete questions
- **Interactive quizzes** with review marking, scoring, explanations and stored attempts
- **Weak-topic analytics** built from every quiz answer you submit

**Making small models reliable:** small batches, strict JSON validation, duplicate removal, shuffled MCQ options, and recovery from truncated output.

---

## 🏗️ Architecture

```mermaid
flowchart TB
    UI["React + Vite + Tailwind<br/>(Vercel)"] -->|REST API| API["FastAPI<br/>(Render)"]
    API --> DB[(SQLite)]
    API --> VEC[("ChromaDB<br/>local mode")]
    API --> KW[("BM25 keyword index<br/>cloud mode")]
    API -->|local| OLL["Ollama<br/>qwen2.5:3b + nomic-embed-text"]
    API -->|cloud demo| GRQ["Groq API<br/>openai/gpt-oss-20b"]
```

### Two ways to run it

| | **Local mode** (default) | **Cloud demo mode** |
|---|---|---|
| Language model | Ollama (`qwen2.5:3b`), fully offline | Groq free API (`openai/gpt-oss-20b`) |
| Retrieval | Semantic search: `nomic-embed-text` embeddings + ChromaDB | Keyword search (BM25) in SQLite |
| Privacy | Your documents never leave your machine | Text is sent to Groq to generate answers |
| Hosting | Your computer | Vercel (website) + Render (API), both free |

The mode is a single setting: `LLM_PROVIDER=ollama` or `LLM_PROVIDER=groq`.

---

## 🛠️ Tech stack

| Layer | Tools |
|---|---|
| **Frontend** | React, Vite, Tailwind CSS |
| **Backend** | Python, FastAPI |
| **RAG** | Embeddings (`nomic-embed-text`), ChromaDB, BM25 keyword search, sentence-aware chunking, prompt engineering |
| **LLM** | Ollama (`qwen2.5:3b`) locally, Groq (`openai/gpt-oss-20b`) in the cloud |
| **Storage** | SQLite, ChromaDB |
| **Deployment** | Vercel, Render, GitHub |

---

## 💻 Run it locally (Windows)

**Prerequisites:** Python 3.10-3.12, Node.js 18+, [Ollama](https://ollama.com/download)

```powershell
# 1. Pull the models
ollama pull qwen2.5:3b
ollama pull nomic-embed-text

# 2. Backend
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env

# 3. Frontend
cd ..\frontend
npm install
npm run build

# 4. Start
cd ..\backend
uvicorn app.main:app --port 8000
```

Open **http://localhost:8000**.

For development, run `npm run dev` inside `frontend` (port 5173) next to the backend.

**Check your setup:**

```powershell
python check_ollama.py     # local mode
python check_groq.py       # cloud mode
python test_phase3c.py     # API test
```

> If the app says **"Ollama not reachable"**, start Ollama with `ollama serve` or open the Ollama app from the Start menu.

---

## ☁️ Deploy the free cloud demo

### Backend on Render

| Setting | Value |
|---|---|
| Root directory | `backend` |
| Build command | `pip install -r requirements-cloud.txt` |
| Start command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health check path | `/api/ping` |

**Environment variables:**

| Name | Value |
|---|---|
| `LLM_PROVIDER` | `groq` |
| `LLM_MODEL` | `openai/gpt-oss-20b` |
| `GROQ_API_KEY` | your key from [console.groq.com](https://console.groq.com) |
| `VECTOR_BACKEND` | `sqlite` |
| `SEED_SAMPLE` | `true` (loads a sample document on every wake-up) |
| `MAX_UPLOAD_MB` | `5` |
| `CORS_ORIGINS` | `*` (or your exact website address) |
| `ACCESS_PASSWORD` | *optional*: set it to require a shared key; leave it unset for an open demo |

### Website on Vercel

| Setting | Value |
|---|---|
| Root directory | `frontend` |
| `VITE_API_URL` | your Render address, with no slash at the end |

> After changing `VITE_API_URL`, **redeploy** Vercel. The value is baked in at build time. Keep `frontend/vercel.json` in the repo so page refreshes don't 404.

**Quick check:** open `https://YOUR-API.onrender.com/api/ping`. It should show `"provider":"groq"`.

---

## 🧠 Design decisions

- **Local-first:** privacy, no API costs and it works offline. The cloud mode exists only so the project can be tried from a link.
- **Grounded answers:** a relevance threshold plus a strict prompt keeps answers inside the uploaded material and prevents invented answers.
- **Reliable generation from small models:** small batches, strict JSON validation, duplicate removal, shuffled MCQ options and recovery from truncated output.
- **Free-tier realism:** retries on rate limits, a sample document loaded on every wake-up, and an optional shared access key.

---

## ⚠️ Limitations

- Scanned (image-only) PDFs aren't supported because there is no OCR. Old `.ppt` / `.doc` files must be re-saved as `.pptx` / `.docx`.
- Keyword search in cloud mode matches words, not meaning, so heavily reworded questions can find less.
- The free cloud server sleeps when idle and clears its data when it does. The demo is a shared workspace, so **don't upload personal files**.
- Free API tiers have daily limits. Review generated questions before using them for real exams.
- Single-user design with no per-user accounts.

---

## 📁 Project structure

```
documind-ai/
├── backend/
│   └── app/
│       ├── routers/      # API endpoints
│       └── services/     # parsing, chunking, retrieval, generation
├── frontend/
│   └── src/
│       ├── pages/
│       ├── components/
│       └── lib/
```

---

## 🔮 Roadmap

- OCR support for scanned PDFs
- Semantic (embedding-based) retrieval in cloud mode
- Per-user accounts and private workspaces
- Export question banks to PDF and Anki

---

<div align="center">

Built by **Safa Kaware** · [GitHub](https://github.com/safa-kaware)

If this project helped you, consider giving it a ⭐

</div>
