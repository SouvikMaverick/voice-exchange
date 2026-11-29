from .domain import DAYS, category_label, daily_rate
from .models import Listing, ListingMedia, User


def availability_text(av: dict | None) -> str:
    if not av or not av.get("start"):
        return "Availability not specified"
    window = f"{av['start']}–{av['end']}" if av.get("end") else f"from {av['start']}"
    days = av.get("days")
    if not days or len(days) == 7:
        return f"{window} daily"
    return f"{window} ({', '.join(DAYS[d] for d in days)})"


def media_out(m: ListingMedia) -> dict:
    analysis = m.analysis or {}
    return {
        "id": m.id,
        "type": m.media_type,
        "url": f"/api/media/{m.id}/file",
        "thumbnail_url": f"/api/media/{m.id}/thumb" if m.thumbnail_key else None,
        "mime_type": m.mime_type,
        "file_size": m.file_size,
        "duration_seconds": m.duration_seconds,
        "original_filename": m.original_filename,
        "is_sample": m.is_sample,
        "analysis": {
            "description": analysis.get("description"),
            "detected_objects": analysis.get("detected_objects", []),
            "confidence": analysis.get("confidence"),
            "simulated": analysis.get("simulated"),
            "source": analysis.get("source"),
        }
        if analysis
        else None,
    }


def user_out(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "phone": u.phone, "user_type": u.user_type, "location": u.location}


def listing_out(l: Listing, viewer: User | None = None) -> dict:
    r = l.resource
    attrs = r.attributes or {}
    is_owner = viewer is not None and viewer.id == r.owner_id
    out = {
        "id": l.id,
        "resource_id": r.id,
        "published": l.published,
        "status": r.status,
        "name": r.name,
        "category": r.category,
        "category_label": category_label(r.category),
        "description": r.description,
        "city": r.city,
        "location": r.location,
        "lat": r.lat,
        "lng": r.lng,
        "capacity": r.capacity,
        "price_amount": r.price_amount,
        "price_unit": r.price_unit,
        "daily_rate": daily_rate(r.price_amount, r.price_unit),
        "availability": l.availability or {},
        "availability_text": availability_text(l.availability),
        "duration": l.duration,
        "visual_summary": l.visual_summary,
        "equipment": attrs.get("equipment", []),
        "facilities": attrs.get("facilities", []),
        "access_conditions": attrs.get("access_conditions"),
        "contact_preferences": attrs.get("contact_preferences"),
        "operating_hours": attrs.get("operating_hours"),
        "media": [media_out(m) for m in l.media],
        "owner": {"id": r.owner.id, "name": r.owner.name, "location": r.owner.location},
        "is_owner": is_owner,
        "created_at": l.created_at.isoformat(),
    }
    if is_owner:
        out["min_price"] = r.min_price
        out["owner"]["phone"] = r.owner.phone
    return out
