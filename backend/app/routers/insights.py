from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user, optional_user
from ..domain import category_label
from ..models import Enquiry, Listing, Negotiation, Resource, User
from ..serializers import listing_out
from ..services import demand as demand_svc
from ..services import inventory as inventory_svc
from .listings import load_listing

router = APIRouter(tags=["insights"])


@router.get("/inventory")
def inventory(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return inventory_svc.overview(db, user.id)


@router.post("/inventory/{resource_id}/draft", status_code=201)
def inventory_draft(resource_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    resource = db.get(Resource, resource_id)
    if not resource or resource.owner_id != user.id:
        raise HTTPException(404, "Resource not found")
    analysis = inventory_svc.analyse_resource(db, resource)
    if not analysis:
        raise HTTPException(409, "No idle capacity detected for this resource")
    listing = inventory_svc.create_draft_listing(db, resource, analysis["suggestion"]["availability"])
    return listing_out(load_listing(db, listing.id), user)


@router.get("/demand")
def demand(category: str = "commercial_kitchen", db: Session = Depends(get_db)):
    return demand_svc.overview(db, category)


@router.get("/dashboard")
def dashboard(user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    active = db.execute(select(func.count(Listing.id)).where(Listing.published.is_(True))).scalar() or 0
    by_cat = db.execute(
        select(Resource.category, func.count(Listing.id))
        .join(Listing, Listing.resource_id == Resource.id)
        .where(Listing.published.is_(True))
        .group_by(Resource.category)
    ).all()

    owners = db.execute(select(Resource.owner_id).distinct()).scalars().all()
    idle_hours, revenue = 0.0, 0
    for owner_id in owners:
        o = inventory_svc.overview(db, owner_id)
        idle_hours += o["total_idle_hours_per_week"]
        revenue += o["potential_monthly_revenue"]

    enquiries = 0
    negotiations = 0
    if user:
        enquiries = db.execute(
            select(func.count(Enquiry.id))
            .join(Listing, Listing.id == Enquiry.listing_id)
            .join(Resource, Resource.id == Listing.resource_id)
            .where(((Enquiry.buyer_id == user.id) | (Resource.owner_id == user.id)) & (Enquiry.status == "pending"))
        ).scalar() or 0
        negotiations = db.execute(
            select(func.count(Negotiation.id)).where(Negotiation.status.in_(["open", "proposed_agreement"]))
        ).scalar() or 0

    recent = db.execute(select(Listing.id).where(Listing.published.is_(True)).order_by(Listing.id.desc()).limit(4)).scalars().all()
    demand = demand_svc.overview(db)
    actions = []
    if user and user.user_type in ("provider", "both"):
        mine = inventory_svc.overview(db, user.id)
        for item in mine["items"][:2]:
            actions.append({"title": item["suggestion"]["headline"], "target": "inventory"})
    for rec in (demand.get("recommendations") or [])[:2]:
        actions.append({"title": rec, "target": "demand"})
    actions.append({"title": "Describe what you need by voice and let Resource Fusion assemble a bundle.", "target": "fusion"})

    return {
        "active_listings": active,
        "categories": [{"category": c, "label": category_label(c), "count": n} for c, n in by_cat],
        "idle_hours_per_week": round(idle_hours, 1),
        "potential_monthly_revenue": revenue,
        "pending_enquiries": enquiries,
        "open_negotiations": negotiations,
        "recent_listings": [listing_out(load_listing(db, i), user) for i in recent],
        "top_opportunities": (demand.get("opportunities") or [])[:3],
        "recommended_actions": actions,
        "synthetic_note": "Idle-hours, revenue potential and demand figures use synthetic demonstration data.",
    }
