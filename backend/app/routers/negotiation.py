from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..deps import current_user
from ..models import Enquiry, Negotiation, User
from ..services import negotiation as engine

router = APIRouter(prefix="/negotiations", tags=["negotiation"])


class StartIn(BaseModel):
    enquiry_id: int
    buyer_maximum: float = Field(gt=0, le=100_000_000)
    period_days: int = Field(default=1, ge=1, le=365)
    auto_run: bool = False


class OfferIn(BaseModel):
    amount: float = Field(gt=0, le=100_000_000)


def _role(neg: Negotiation, user: User) -> str:
    e = neg.enquiry
    if e.buyer_id == user.id:
        return "buyer"
    if e.listing.resource.owner_id == user.id:
        return "seller"
    raise HTTPException(403, "You are not a party to this negotiation")


def neg_out(neg: Negotiation, user: User) -> dict:
    role = _role(neg, user)
    reveal = settings.demo_reveal_bounds
    r = neg.enquiry.listing.resource
    return {
        "id": neg.id,
        "enquiry_id": neg.enquiry_id,
        "listing_id": neg.enquiry.listing_id,
        "listing_name": r.name,
        "role": role,
        "buyer": {"id": neg.enquiry.buyer.id, "name": neg.enquiry.buyer.name},
        "seller": {"id": r.owner.id, "name": r.owner.name},
        "status": neg.status,
        "round_count": neg.round_count,
        "max_rounds": neg.max_rounds,
        "period_days": neg.period_days,
        "asking_price": neg.asking_price,
        "proposed_price": neg.proposed_price,
        "buyer_maximum": neg.buyer_maximum if reveal or role == "buyer" else None,
        "seller_minimum": neg.seller_minimum if reveal or role == "seller" else None,
        "bounds_visible_for_demo": reveal,
        "approvals": neg.approvals,
        "binding": neg.status == "confirmed",
        "notice": "AI negotiation produces a proposed agreement only. Nothing is booked until both parties approve."
        if neg.status != "confirmed"
        else "Both parties approved. Booking confirmed.",
        "offers": [
            {"id": o.id, "by": o.offered_by, "amount": o.amount, "message": o.message, "status": o.status, "created_at": o.created_at.isoformat()}
            for o in neg.offers
        ],
    }


def _get(db: Session, neg_id: int, user: User) -> Negotiation:
    neg = db.get(Negotiation, neg_id)
    if not neg:
        raise HTTPException(404, "Negotiation not found")
    _role(neg, user)
    return neg


def _call(fn, *args):
    try:
        return fn(*args)
    except engine.NegotiationError as exc:
        raise HTTPException(exc.status, exc.message) from exc


@router.post("", status_code=201)
def start(body: StartIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    enquiry = db.get(Enquiry, body.enquiry_id)
    if not enquiry or enquiry.buyer_id != user.id:
        raise HTTPException(404, "Enquiry not found")
    neg = _call(engine.start_negotiation, db, enquiry, body.buyer_maximum, body.period_days)
    if body.auto_run:
        _call(engine.auto_run, db, neg)
    return neg_out(neg, user)


@router.get("")
def list_negotiations(enquiry_id: int | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Negotiation).order_by(Negotiation.id.desc())
    if enquiry_id:
        stmt = stmt.where(Negotiation.enquiry_id == enquiry_id)
    out = []
    for n in db.execute(stmt).scalars():
        try:
            out.append(neg_out(n, user))
        except HTTPException:
            continue
    return out


@router.get("/{neg_id}")
def get(neg_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return neg_out(_get(db, neg_id, user), user)


def _buyer_only(neg: Negotiation, user: User) -> None:
    if _role(neg, user) != "buyer":
        raise HTTPException(403, "Only the buyer can do this")


@router.post("/{neg_id}/offer")
def offer(neg_id: int, body: OfferIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    neg = _get(db, neg_id, user)
    _buyer_only(neg, user)
    _call(engine.submit_buyer_offer, db, neg, body.amount)
    return neg_out(neg, user)


@router.post("/{neg_id}/auto-run")
def auto_run(neg_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    neg = _get(db, neg_id, user)
    _buyer_only(neg, user)
    _call(engine.auto_run, db, neg)
    return neg_out(neg, user)


@router.post("/{neg_id}/accept-counter")
def accept_counter(neg_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    neg = _get(db, neg_id, user)
    _buyer_only(neg, user)
    _call(engine.accept_counter, db, neg)
    return neg_out(neg, user)


@router.post("/{neg_id}/approve")
def approve(neg_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    neg = _get(db, neg_id, user)
    _call(engine.approve, db, neg, _role(neg, user))
    return neg_out(neg, user)


@router.post("/{neg_id}/reject")
def reject(neg_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    neg = _get(db, neg_id, user)
    _call(engine.reject, db, neg)
    return neg_out(neg, user)
