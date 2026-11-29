from concurrent.futures import ThreadPoolExecutor

from sqlalchemy.orm import Session

from ..config import settings
from ..models import Listing, ListingMedia
from .ai import service as ai
from .media import storage


def _analyse_one(m: ListingMedia) -> dict:
    if m.media_type == "image":
        return ai.analyze_image(storage.read(m.storage_key))
    frames = []
    for k in m.frame_keys or []:
        try:
            frames.append(storage.read(k))
        except OSError:
            continue
    return ai.analyze_frames(frames)


def analyse_media(db: Session, listing: Listing) -> tuple[list[dict], list[dict]]:
    """Analyse each media file once and reuse the stored result afterwards. Returns (image, video) insights."""
    todo = [m for m in listing.media if m.analysis is None or (m.analysis.get("simulated") and settings.ai_enabled)][:8]
    if todo:
        with ThreadPoolExecutor(max_workers=4) as pool:
            for m, result in zip(todo, pool.map(_analyse_one, todo)):
                m.analysis = result
        db.commit()
    images = [m.analysis for m in listing.media if m.media_type == "image" and m.analysis]
    videos = [m.analysis for m in listing.media if m.media_type == "video" and m.analysis]
    return images, videos


def existing_fields(listing: Listing) -> dict:
    r = listing.resource
    attrs = r.attributes or {}
    return {
        "category": r.category if r.category != "other" else None,
        "name": r.name if r.name != "Untitled resource" else None,
        "location": r.location,
        "price_amount": r.price_amount,
        "price_unit": r.price_unit if r.price_amount is not None else None,
        "capacity": r.capacity,
        "availability": listing.availability or None,
        "equipment": attrs.get("equipment"),
        "facilities": attrs.get("facilities"),
    }
