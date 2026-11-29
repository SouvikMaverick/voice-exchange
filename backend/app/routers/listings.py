import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from ..db import get_db
from ..deps import current_user, optional_user
from ..domain import AREAS, CATEGORIES, daily_rate
from ..models import Listing, Resource, User
from ..serializers import listing_out
from ..services.media import storage

router = APIRouter(tags=["listings"])
HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
UNITS = {"hour", "day", "week", "month", "trip"}


class AvailabilityIn(BaseModel):
    days: list[int] | None = None
    start: str | None = None
    end: str | None = None

    @field_validator("start", "end")
    @classmethod
    def _hhmm(cls, v):
        if v is not None and not HHMM.match(v):
            raise ValueError("Use 24-hour HH:MM")
        return v

    @field_validator("days")
    @classmethod
    def _days(cls, v):
        if v is not None and not all(0 <= d <= 6 for d in v):
            raise ValueError("Days must be 0 (Mon) to 6 (Sun)")
        return v


class ListingFields(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    category: str | None = None
    description: str | None = Field(default=None, max_length=4000)
    location: str | None = Field(default=None, max_length=120)
    city: str | None = Field(default=None, max_length=80)
    capacity: str | None = Field(default=None, max_length=120)
    price_amount: float | None = Field(default=None, ge=0, le=100_000_000)
    price_unit: str | None = None
    min_price: float | None = Field(default=None, ge=0, le=100_000_000)
    availability: AvailabilityIn | None = None
    duration: str | None = Field(default=None, max_length=80)
    visual_summary: str | None = Field(default=None, max_length=2000)
    equipment: list[str] | None = None
    facilities: list[str] | None = None
    access_conditions: str | None = Field(default=None, max_length=500)
    contact_preferences: str | None = Field(default=None, max_length=300)
    operating_hours: AvailabilityIn | None = None

    @field_validator("category")
    @classmethod
    def _cat(cls, v):
        if v is not None and v not in CATEGORIES:
            raise ValueError(f"Unknown category. Use one of {', '.join(CATEGORIES)}")
        return v

    @field_validator("price_unit")
    @classmethod
    def _unit(cls, v):
        if v is not None and v not in UNITS:
            raise ValueError(f"price_unit must be one of {sorted(UNITS)}")
        return v


class PublishIn(BaseModel):
    confirm: bool = False


def apply_fields(listing: Listing, data: ListingFields) -> None:
    r = listing.resource
    payload = data.model_dump(exclude_unset=True)
    for key in ("name", "category", "description", "location", "city", "capacity", "price_amount", "price_unit", "min_price"):
        if key in payload and payload[key] is not None:
            setattr(r, key, payload[key])
    if r.location in AREAS:
        r.lat, r.lng = AREAS[r.location]
    attrs = dict(r.attributes or {})
    for key in ("equipment", "facilities", "access_conditions", "contact_preferences"):
        if key in payload and payload[key] is not None:
            attrs[key] = payload[key]
    if payload.get("operating_hours"):
        attrs["operating_hours"] = payload["operating_hours"]
    r.attributes = attrs
    if payload.get("availability") is not None:
        listing.availability = {k: v for k, v in payload["availability"].items() if v is not None}
    for key in ("duration", "visual_summary"):
        if key in payload and payload[key] is not None:
            setattr(listing, key, payload[key])


def load_listing(db: Session, listing_id: int) -> Listing | None:
    stmt = (
        select(Listing)
        .where(Listing.id == listing_id)
        .options(joinedload(Listing.resource).joinedload(Resource.owner), joinedload(Listing.media))
    )
    return db.execute(stmt).unique().scalar_one_or_none()


def owned_listing(db: Session, listing_id: int, user: User) -> Listing:
    listing = load_listing(db, listing_id)
    if not listing:
        raise HTTPException(404, "Listing not found")
    if listing.resource.owner_id != user.id:
        raise HTTPException(403, "Only the listing owner can do this")
    return listing


def create_draft(db: Session, user: User) -> Listing:
    resource = Resource(owner_id=user.id, status="draft", city="Bengaluru", location=user.location if user.location in AREAS else None)
    listing = Listing(resource=resource, published=False)
    if resource.location:
        resource.lat, resource.lng = AREAS[resource.location]
    db.add_all([resource, listing])
    db.flush()
    return listing


@router.post("/listings", status_code=201)
def create_listing(body: ListingFields | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    listing = create_draft(db, user)
    if body:
        apply_fields(listing, body)
    db.commit()
    return listing_out(load_listing(db, listing.id), user)


@router.get("/listings")
def list_listings(
    q: str | None = None,
    category: str | None = None,
    location: str | None = None,
    max_daily_price: float | None = None,
    mine: bool = False,
    user: User | None = Depends(optional_user),
    db: Session = Depends(get_db),
):
    stmt = select(Listing).join(Resource).options(joinedload(Listing.resource).joinedload(Resource.owner), joinedload(Listing.media))
    if mine:
        if not user:
            raise HTTPException(401, "Select a demo user")
        stmt = stmt.where(Resource.owner_id == user.id)
    else:
        stmt = stmt.where(Listing.published.is_(True))
    if category:
        stmt = stmt.where(Resource.category == category)
    if location:
        stmt = stmt.where(Resource.location == location)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(Resource.name.ilike(like), Resource.description.ilike(like), Listing.visual_summary.ilike(like)))
    listings = db.execute(stmt.order_by(Listing.id.desc())).unique().scalars().all()
    if max_daily_price is not None:
        listings = [l for l in listings if (daily_rate(l.resource.price_amount, l.resource.price_unit) or 0) <= max_daily_price]
    return [listing_out(l, user) for l in listings]


@router.get("/listings/{listing_id}")
def get_listing(listing_id: int, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    listing = load_listing(db, listing_id)
    if not listing or (not listing.published and (not user or user.id != listing.resource.owner_id)):
        raise HTTPException(404, "Listing not found")
    return listing_out(listing, user)


@router.put("/listings/{listing_id}")
def update_listing(listing_id: int, body: ListingFields, user: User = Depends(current_user), db: Session = Depends(get_db)):
    listing = owned_listing(db, listing_id, user)
    apply_fields(listing, body)
    db.commit()
    return listing_out(load_listing(db, listing_id), user)


def missing_for_publish(listing: Listing) -> list[str]:
    r, av = listing.resource, listing.availability or {}
    missing = []
    if not r.name or r.name == "Untitled resource":
        missing.append("name")
    if r.category == "other":
        missing.append("category")
    if not r.location:
        missing.append("location")
    if r.price_amount is None:
        missing.append("price_amount")
    if not (av.get("start") and av.get("end")):
        missing.append("availability")
    return missing


@router.post("/listings/{listing_id}/publish")
def publish_listing(listing_id: int, body: PublishIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    listing = owned_listing(db, listing_id, user)
    if not body.confirm:
        raise HTTPException(422, "Explicit approval is required to publish (confirm=true)")
    missing = missing_for_publish(listing)
    if missing:
        raise HTTPException(422, {"message": "Listing is incomplete", "missing_fields": missing})
    listing.published = True
    listing.resource.status = "active"
    db.commit()
    return listing_out(load_listing(db, listing_id), user)


@router.post("/listings/{listing_id}/unpublish")
def unpublish_listing(listing_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    listing = owned_listing(db, listing_id, user)
    listing.published = False
    db.commit()
    return listing_out(load_listing(db, listing_id), user)


@router.delete("/listings/{listing_id}", status_code=204)
def delete_listing(listing_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    listing = owned_listing(db, listing_id, user)
    if listing.published:
        raise HTTPException(409, "Unpublish the listing before deleting it")
    for m in listing.media:
        storage.delete(m.storage_key)
        storage.delete(m.thumbnail_key)
        for k in m.frame_keys or []:
            storage.delete(k)
    resource = listing.resource
    db.delete(listing)
    db.flush()
    if not resource.listings:
        db.delete(resource)
    db.commit()


@router.get("/resources")
def my_resources(user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Resource).where(Resource.owner_id == user.id).options(joinedload(Resource.listings))
    out = []
    for r in db.execute(stmt).unique().scalars():
        out.append(
            {
                "id": r.id,
                "name": r.name,
                "category": r.category,
                "location": r.location,
                "status": r.status,
                "listing_ids": [l.id for l in r.listings],
                "published_listings": sum(1 for l in r.listings if l.published),
            }
        )
    return out


@router.get("/resources/{resource_id}")
def get_resource(resource_id: int, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    r = db.get(Resource, resource_id)
    if not r:
        raise HTTPException(404, "Resource not found")
    listings = [listing_out(load_listing(db, l.id), user) for l in r.listings if l.published or (user and user.id == r.owner_id)]
    return {"id": r.id, "name": r.name, "category": r.category, "location": r.location, "listings": listings}
