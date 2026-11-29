from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings
from .db import Base, SessionLocal, engine
from .routers import ai, chat, discovery, enquiries, insights, listings, media, negotiation, users, chat_live


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    from .models import User
    from .seed import seed_all

    with SessionLocal() as db:
        if db.query(User).count() == 0:
            seed_all(db)
    yield


app = FastAPI(title="VOICE EXCHANGE API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (users, listings, media, ai, chat, chat_live, discovery, enquiries, negotiation, insights):
    app.include_router(r.router, prefix="/api")


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    return JSONResponse({"detail": "Unexpected server error"}, status_code=500)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "ai_enabled": settings.ai_enabled,
        "gemini_live_enabled": settings.use_gemini_live,
        "supported_languages": settings.languages,
    }
