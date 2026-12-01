"""FastAPI application entry point."""

import logging
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import database
from app.config import get_settings
from app.routers import analytics as analytics_router
from app.routers import chat as chat_router
from app.routers import dashboard as dashboard_router
from app.routers import documents as documents_router
from app.routers import flashcards as flashcards_router
from app.routers import questions as questions_router
from app.routers import quizzes as quizzes_router
from app.routers import settings as settings_router
from app.services import document_processor
from app.services.ollama_client import OllamaError
from app.services.question_generator import GenerationError
from app.services.vector_store import VectorStoreError

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)
logger = logging.getLogger("documind")

# frontend/dist exists after `npm run build`
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.ensure_dirs()
    database.init_db()
    document_processor.recover_interrupted()
    saved_model = database.get_setting("llm_model")
    if saved_model:
        settings.llm_model = saved_model
    logger.info(
        "DocuMind AI started | LLM=%s | Embeddings=%s | Ollama=%s",
        settings.llm_model,
        settings.embed_model,
        settings.ollama_base_url,
    )
    yield


app = FastAPI(title="DocuMind AI API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(OllamaError)
async def ollama_error_handler(request: Request, exc: OllamaError):
    logger.warning("Ollama error: %s", exc)
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": str(exc), "code": "ollama_error"},
    )


@app.exception_handler(VectorStoreError)
async def vector_error_handler(request: Request, exc: VectorStoreError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": str(exc), "code": "vector_error"},
    )


@app.exception_handler(GenerationError)
async def generation_error_handler(request: Request, exc: GenerationError):
    logger.warning("Generation error: %s", exc)
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": str(exc), "code": "generation_error"},
    )


@app.exception_handler(sqlite3.Error)
async def database_error_handler(request: Request, exc: sqlite3.Error):
    logger.exception("Database error")
    return JSONResponse(
        status_code=500,
        content={"detail": "A database error occurred. Please try again.", "code": "db_error"},
    )


app.include_router(settings_router.router)
app.include_router(documents_router.router)
app.include_router(chat_router.router)
app.include_router(questions_router.router)
app.include_router(quizzes_router.router)
app.include_router(flashcards_router.router)
app.include_router(dashboard_router.router)
app.include_router(analytics_router.router)


# ---- Serve the built React app (if `npm run build` has been run) ----
if (FRONTEND_DIST / "index.html").exists():
    _assets = FRONTEND_DIST / "assets"
    if _assets.exists():
        app.mount("/assets", StaticFiles(directory=_assets), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found.")
        candidate = (FRONTEND_DIST / full_path).resolve()
        if full_path and candidate.is_file() and FRONTEND_DIST.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")

else:

    @app.get("/")
    def root():
        return {
            "app": "DocuMind AI API",
            "docs": "/docs",
            "health": "/api/health",
            "note": "Frontend not built. Run `npm run build` in the frontend folder.",
        }