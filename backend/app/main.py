import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .db import Base, SessionLocal, engine
from .routers import candidate, hr
from .worker import Worker, build_default_client

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("app")


def create_app(worker_client=None, start_worker: bool | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        Base.metadata.create_all(engine)
        run_worker = settings.worker_enabled if start_worker is None else start_worker
        worker = None
        if run_worker:
            if worker_client is None and not settings.anthropic_api_key:
                log.warning(
                    "ANTHROPIC_API_KEY is not set. The API runs, but every scoring job will FAIL "
                    "(visible to HR with a retry) until a key is added to backend/.env."
                )
            client = worker_client or build_default_client()
            worker = Worker(SessionLocal, client, settings.worker_poll_seconds, settings.worker_concurrency)
            worker.start()
            log.info("scorer worker started (model=%s)", settings.scorer_model)
        yield
        if worker:
            worker.stop()

    app = FastAPI(title="Interview scoring API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(candidate.router)
    app.include_router(hr.router)

    @app.get("/api/health")
    def health():
        return {"ok": True, "model": settings.scorer_model, "scorer_key_configured": bool(settings.anthropic_api_key)}

    return app


app = create_app()
