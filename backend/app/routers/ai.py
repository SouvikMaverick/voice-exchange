from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..deps import current_user
from ..domain import category_label
from ..models import User
from ..services.ai import service as ai
from ..services.drafting import analyse_media, existing_fields
from .listings import owned_listing

router = APIRouter(prefix="/ai", tags=["ai"])


class TextIn(BaseModel):
    text: str = Field(max_length=4000)


class DraftIn(BaseModel):
    listing_id: int
    transcript: str = Field(default="", max_length=4000)
    text: str = Field(default="", max_length=4000)


@router.get("/status")
def status():
    return {
        "enabled": settings.ai_enabled,
        "provider": "gemini" if settings.ai_enabled else "rules-only",
        "model": settings.gemini_model if settings.ai_enabled else None,
        "note": None if settings.ai_enabled else "No AI key configured: using rule-based parsing; image/video analysis is disabled.",
    }


@router.post("/parse")
def parse(body: TextIn, _: User = Depends(current_user)):
    return ai.parse_text(body.text)


@router.post("/requirement")
def requirement(body: TextIn):
    req = ai.understand_requirement(body.text)
    req["raw"] = body.text
    req["category_labels"] = [category_label(c) for c in req["categories"]]
    return req


@router.post("/listing-draft")
def listing_draft(body: DraftIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    listing = owned_listing(db, body.listing_id, user)
    images, videos = analyse_media(db, listing)
    draft = ai.build_listing_draft(body.transcript, body.text, images, videos, existing_fields(listing))
    draft["media_insights"] = [
        {"media_id": m.id, "type": m.media_type, **(m.analysis or {})} for m in listing.media if m.analysis
    ]
    draft["ai"] = {"enabled": settings.ai_enabled}
    return draft
