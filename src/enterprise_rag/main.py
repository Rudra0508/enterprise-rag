import logging
import uuid

from fastapi import FastAPI, Request

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("enterprise_rag")

app = FastAPI(title="Enterprise RAG", version="0.1.0")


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
