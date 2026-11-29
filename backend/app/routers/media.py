from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..models import ListingMedia, User
from ..serializers import media_out
from ..services import media_store
from ..services.media import MediaError, storage
from .listings import owned_listing

router = APIRouter(tags=["media"])
HEADERS = {"X-Content-Type-Options": "nosniff", "Cache-Control": "public, max-age=3600"}


@router.post("/listings/{listing_id}/media/images", status_code=201)
def upload_images(
    listing_id: int,
    files: list[UploadFile] = File(...),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    listing = owned_listing(db, listing_id, user)
    uploaded, errors = media_store.save_images(db, listing, user, files)
    if not uploaded and errors:
        raise HTTPException(errors[0]["status"], errors[0]["message"])
    db.commit()
    return {"uploaded": [media_out(m) for m in uploaded], "errors": errors}


@router.post("/listings/{listing_id}/media/video", status_code=201)
def upload_video(
    listing_id: int,
    file: UploadFile = File(...),
    frames: list[UploadFile] = File(default=[]),
    duration_seconds: float | None = Form(default=None),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    listing = owned_listing(db, listing_id, user)
    try:
        m = media_store.save_video(db, listing, user, file, frames, duration_seconds)
    except MediaError as exc:
        raise HTTPException(exc.status, exc.message) from exc
    db.commit()
    return media_out(m)


def _get_media(db: Session, media_id: int) -> ListingMedia:
    m = db.get(ListingMedia, media_id)
    if not m:
        raise HTTPException(404, "Media not found")
    return m


@router.get("/media/{media_id}/file")
def media_file(media_id: int, db: Session = Depends(get_db)):
    m = _get_media(db, media_id)
    try:
        return FileResponse(storage.path_for(m.storage_key), media_type=m.mime_type, headers=HEADERS)
    except (MediaError, FileNotFoundError):
        raise HTTPException(404, "Media file missing")


@router.get("/media/{media_id}/thumb")
def media_thumb(media_id: int, db: Session = Depends(get_db)):
    m = _get_media(db, media_id)
    if not m.thumbnail_key:
        raise HTTPException(404, "No thumbnail")
    try:
        return FileResponse(storage.path_for(m.thumbnail_key), media_type="image/jpeg", headers=HEADERS)
    except (MediaError, FileNotFoundError):
        raise HTTPException(404, "Thumbnail missing")


@router.delete("/media/{media_id}", status_code=204)
def delete_media(media_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    m = _get_media(db, media_id)
    if m.owner_id != user.id:
        raise HTTPException(403, "Only the owner can delete this media")
    for key in [m.storage_key, m.thumbnail_key, *(m.frame_keys or [])]:
        storage.delete(key)
    db.delete(m)
    db.commit()
