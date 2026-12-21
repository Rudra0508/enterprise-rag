# src/enterprise_rag/main.py
import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from enterprise_rag.api.auth import router as auth_router
from enterprise_rag.api.chat import router as chat_router
from enterprise_rag.api.documents import router as documents_router
from enterprise_rag.api.knowledge_bases import router as knowledge_bases_router
from enterprise_rag.api.users import router as users_router
from enterprise_rag.api.workspaces import router as workspaces_router
from enterprise_rag.core.errors import AppError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("enterprise_rag")

app = FastAPI(title="Enterprise RAG", version="0.1.0")
app.include_router(auth_router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(users_router, prefix="/api/v1/users", tags=["users"])
app.include_router(workspaces_router, prefix="/api/v1/workspaces", tags=["workspaces"])
app.include_router(
    knowledge_bases_router,
    prefix="/api/v1/workspaces/{workspace_id}/knowledge-bases",
    tags=["knowledge bases"],
)
app.include_router(chat_router, prefix="/api/v1/workspaces/{workspace_id}", tags=["chat"])
app.include_router(
    documents_router,
    prefix="/api/v1/workspaces/{workspace_id}/knowledge-bases/{kb_id}/documents",
    tags=["documents"],
)


@app.exception_handler(AppError)
async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    logger.info(
        "request_id=%s %s %s -> %s",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
    )
    return response


@app.get("/health")
def health():
    return {"status": "ok"}
