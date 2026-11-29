"""Shared upload handling used by both the REST media endpoints and the chat endpoint."""
from fastapi import UploadFile
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Listing, ListingMedia, User
from . import media as mediasvc
from .media import MediaError, storage

MB = 1024 * 1024


def save_images(db: Session, listing: Listing, user: User, files: list[UploadFile]) -> tuple[list[ListingMedia], list[dict]]:
    existing = sum(1 for m in listing.media if m.media_type == "image")
    uploaded: list[ListingMedia] = []
    errors: list[dict] = []
    for f in files:
        key = thumb = None
        try:
            if existing + len(uploaded) >= settings.max_images_per_listing:
                raise MediaError(f"At most {settings.max_images_per_listing} images per listing", 409)
            data = mediasvc.read_limited(f.file, int(settings.max_image_mb * MB))
            kind, _ = mediasvc.sniff(data)
            if kind != "image":
                raise MediaError("Expected an image file", 415)
            main, thumb_bytes, _, _ = mediasvc.process_image(data)
            key = storage.save(main, "jpg", "images")
            thumb = storage.save(thumb_bytes, "jpg", "thumbs")
            m = ListingMedia(
                listing_id=listing.id,
                owner_id=user.id,
                media_type="image",
                storage_key=key,
                thumbnail_key=thumb,
                original_filename=(f.filename or "")[:255],
                mime_type="image/jpeg",
                file_size=len(main),
            )
            db.add(m)
            db.flush()
            uploaded.append(m)
        except MediaError as exc:
            storage.delete(key)
            storage.delete(thumb)
            errors.append({"filename": f.filename, "message": exc.message, "status": exc.status})
    return uploaded, errors


def save_video(
    db: Session,
    listing: Listing,
    user: User,
    file: UploadFile,
    frames: list[UploadFile],
    duration_seconds: float | None,
) -> ListingMedia:
    """Raises MediaError on any validation problem; cleans up partial files."""
    if any(m.media_type == "video" for m in listing.media):
        raise MediaError("This listing already has a video. Delete it first.", 409)
    keys: list[str] = []
    try:
        data = mediasvc.read_limited(file.file, int(settings.max_video_mb * MB))
        kind, sub = mediasvc.sniff(data)
        if kind != "video":
            raise MediaError("Expected an MP4 or WebM video", 415)
        duration = mediasvc.mp4_duration_seconds(data) if sub == "mp4" else None
        if duration is None and duration_seconds and 0 < duration_seconds < 3600:
            duration = duration_seconds
        if duration is not None and duration > settings.max_video_seconds + 1:
            raise MediaError(f"Video is {duration:.0f}s; the limit is {settings.max_video_seconds:.0f}s", 422)

        frame_keys = []
        for fr in frames[:6]:
            frame_keys.append(storage.save(mediasvc.prepare_frame(mediasvc.read_limited(fr.file, 4 * MB)), "jpg", "frames"))
        keys.extend(frame_keys)
        thumb_key = None
        if frame_keys:
            _, thumb_bytes, _, _ = mediasvc.process_image(storage.read(frame_keys[0]))
            thumb_key = storage.save(thumb_bytes, "jpg", "thumbs")
            keys.append(thumb_key)
        video_key = storage.save(data, sub, "videos")
        m = ListingMedia(
            listing_id=listing.id,
            owner_id=user.id,
            media_type="video",
            storage_key=video_key,
            thumbnail_key=thumb_key,
            frame_keys=frame_keys,
            original_filename=(file.filename or "")[:255],
            mime_type=mediasvc.VIDEO_MIMES[sub],
            file_size=len(data),
            duration_seconds=duration,
        )
        db.add(m)
        db.flush()
        return m
    except MediaError:
        for k in keys:
            storage.delete(k)
        raise
