from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..models import Enquiry, Listing, Resource, User
from ..serializers import user_out
from ..services.fusion import refresh_bundle_status

router = APIRouter(prefix="/enquiries", tags=["enquiries"])


class EnquiryIn(BaseModel):
    listing_id: int
    requirement: str = Field(default="", max_length=1000)
    proposed_price: float | None = Field(default=None, ge=0)


class StatusIn(BaseModel):
    status: str


def enquiry_out(e: Enquiry, viewer: User) -> dict:
    r = e.listing.resource
    return {
        "id": e.id,
        "listing_id": e.listing_id,
        "listing_name": r.name,
        "category": r.category,
        "location": r.location,
        "buyer": user_out(e.buyer) | {"phone": e.buyer.phone if r.owner_id == viewer.id else None},
        "seller": {"id": r.owner.id, "name": r.owner.name},
        "requirement": e.requirement,
        "proposed_price": e.proposed_price,
        "bundle_id": e.bundle_id,
        "status": e.status,
        "role": "seller" if r.owner_id == viewer.id else "buyer",
        "created_at": e.created_at.isoformat(),
    }


@router.post("", status_code=201)
def create_enquiry(body: EnquiryIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    listing = db.get(Listing, body.listing_id)
    if not listing or not listing.published:
        raise HTTPException(404, "Listing not found")
    if listing.resource.owner_id == user.id:
        raise HTTPException(409, "You cannot enquire about your own listing")
    e = Enquiry(buyer_id=user.id, listing_id=listing.id, requirement=body.requirement, proposed_price=body.proposed_price)
    db.add(e)
    db.commit()
    return enquiry_out(e, user)


@router.get("")
def my_enquiries(user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = (
        select(Enquiry)
        .join(Listing, Listing.id == Enquiry.listing_id)
        .join(Resource, Resource.id == Listing.resource_id)
        .where((Enquiry.buyer_id == user.id) | (Resource.owner_id == user.id))
        .order_by(Enquiry.id.desc())
    )
    return [enquiry_out(e, user) for e in db.execute(stmt).scalars()]


@router.patch("/{enquiry_id}/status")
def update_status(enquiry_id: int, body: StatusIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    e = db.get(Enquiry, enquiry_id)
    if not e:
        raise HTTPException(404, "Enquiry not found")
    is_seller = e.listing.resource.owner_id == user.id
    allowed = {"accepted", "declined"} if is_seller else {"withdrawn"} if e.buyer_id == user.id else set()
    if body.status not in allowed:
        raise HTTPException(403, f"You can only set: {', '.join(sorted(allowed)) or 'nothing'}")
    if e.status not in ("pending",):
        raise HTTPException(409, f"Enquiry is already {e.status}")
    e.status = body.status
    db.commit()
    refresh_bundle_status(db, e.bundle_id)
    return enquiry_out(e, user)
