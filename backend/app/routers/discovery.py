from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user, optional_user
from ..domain import category_label
from ..models import Enquiry, ResourceBundle, User
from ..serializers import listing_out
from ..services import fusion
from ..services.ai import service as ai
from ..services.matching import estimated_cost, match_listings
from .listings import load_listing

router = APIRouter(tags=["discovery"])


class SearchIn(BaseModel):
    text: str = Field(default="", max_length=2000)
    categories: list[str] | None = None
    budget: float | None = Field(default=None, ge=0)
    location: str | None = None
    period_days: int = Field(default=10, ge=1, le=365)


def build_requirement(body: SearchIn) -> dict:
    req = ai.understand_requirement(body.text) if body.text.strip() else {"categories": [], "keywords": [], "intent": None, "title": None, "budget": None, "location": None, "city": None, "source": "form"}
    req["raw"] = body.text
    if body.categories:
        req["categories"] = body.categories
    if body.budget is not None:
        req["budget"] = body.budget
    if body.location:
        req["location"] = body.location
    return req


@router.post("/search")
def search(body: SearchIn, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    req = build_requirement(body)
    if not req["categories"] and not req["keywords"]:
        raise HTTPException(422, "Describe what you need, for example 'a commercial kitchen in Koramangala under ₹20,000'.")
    matches = match_listings(db, req, limit=12, period_days=body.period_days)
    return {
        "requirement": {**req, "category_labels": [category_label(c) for c in req["categories"]]},
        "period_days": body.period_days,
        "results": [
            {
                "score": m["score"],
                "reasons": m["reasons"],
                "estimated_cost": estimated_cost(m["listing"], body.period_days),
                "listing": listing_out(m["listing"], user),
            }
            for m in matches
        ],
    }


def bundle_out(db: Session, b: ResourceBundle, viewer: User | None) -> dict:
    items = []
    for i in b.items:
        enquiry = db.get(Enquiry, i.enquiry_id) if i.enquiry_id else None
        listing = load_listing(db, i.listing_id)
        items.append(
            {
                "id": i.id,
                "requirement": i.requirement,
                "requirement_label": category_label(i.requirement),
                "estimated_price": i.estimated_price,
                "availability_status": i.availability_status,
                "enquiry_id": i.enquiry_id,
                "enquiry_status": enquiry.status if enquiry else None,
                "match": (b.details.get("match") or {}).get(i.requirement),
                "listing": listing_out(listing, viewer),
            }
        )
    return {
        "id": b.id,
        "title": b.title,
        "description": b.description,
        "budget": b.budget,
        "period_days": b.period_days,
        "estimated_total": b.estimated_total,
        "feasibility_score": b.feasibility_score,
        "status": b.status,
        "details": {k: v for k, v in b.details.items() if k not in ("match", "alternatives")},
        "items": items,
        "created_at": b.created_at.isoformat(),
    }


@router.post("/fusion/generate", status_code=201)
def generate(body: SearchIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    req = build_requirement(body)
    try:
        bundle = fusion.generate_bundle(db, user, req, body.period_days)
    except fusion.FusionError as exc:
        raise HTTPException(422, str(exc)) from exc
    out = bundle_out(db, bundle, user)
    out["requirement"] = {**req, "category_labels": [category_label(c) for c in req["categories"]]}
    return out


@router.get("/fusion/bundles")
def my_bundles(user: User = Depends(current_user), db: Session = Depends(get_db)):
    bundles = db.execute(
        select(ResourceBundle).where(ResourceBundle.buyer_id == user.id).order_by(ResourceBundle.id.desc())
    ).scalars().all()
    return [bundle_out(db, b, user) for b in bundles]


def _own_bundle(db: Session, bundle_id: int, user: User) -> ResourceBundle:
    b = db.get(ResourceBundle, bundle_id)
    if not b or b.buyer_id != user.id:
        raise HTTPException(404, "Bundle not found")
    return b


@router.get("/fusion/bundles/{bundle_id}")
def get_bundle(bundle_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return bundle_out(db, _own_bundle(db, bundle_id, user), user)


@router.post("/fusion/bundles/{bundle_id}/enquire")
def enquire_bundle(bundle_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    bundle = _own_bundle(db, bundle_id, user)
    if not bundle.items:
        raise HTTPException(422, "This bundle has no resources to enquire about")
    fusion.send_bundle_enquiries(db, bundle)
    return bundle_out(db, bundle, user)
