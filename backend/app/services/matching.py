from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ..domain import AREAS, category_label, daily_rate, haversine_km
from ..models import Listing, Resource
from ..serializers import availability_text

STOPWORDS = {"want", "need", "start", "with", "budget", "have", "from", "that", "this", "looking", "rent", "find", "bengaluru", "bangalore"}


def listing_text(l: Listing) -> str:
    r = l.resource
    attrs = r.attributes or {}
    parts = [r.name, r.description, " ".join(attrs.get("equipment", [])), " ".join(attrs.get("facilities", [])), l.visual_summary or ""]
    return " ".join(p for p in parts if p).lower()


def estimated_cost(l: Listing, period_days: int) -> float | None:
    rate = daily_rate(l.resource.price_amount, l.resource.price_unit)
    return None if rate is None else round(rate * period_days, 2)


def location_distance_km(a: str | None, b: str | None) -> float | None:
    if a in AREAS and b in AREAS:
        return haversine_km(AREAS[a], AREAS[b])
    return None


def score_listing(l: Listing, req: dict, budget_share: float | None, period_days: int) -> tuple[float, list[str]] | None:
    r = l.resource
    categories = req.get("categories") or []
    keywords = [k for k in req.get("keywords", []) if k not in STOPWORDS]
    text = listing_text(l)
    score, reasons = 0.0, []

    if categories:
        if r.category not in categories:
            return None
        score += 40
        reasons.append(f"Matches the {category_label(r.category)} requirement")
    else:
        hits = [k for k in keywords if k in text]
        if not hits:
            return None
        score += 20 + min(20, 5 * len(hits))
        reasons.append(f"Mentions {', '.join(hits[:3])}")

    want = req.get("location")
    if want:
        if r.location == want:
            score += 25
            reasons.append(f"Located in {want}")
        else:
            dist = location_distance_km(want, r.location)
            if dist is not None and dist <= 6:
                score += 18
                reasons.append(f"Only {dist:.1f} km from {want}")
            elif dist is not None and dist <= 12:
                score += 8
                reasons.append(f"{dist:.0f} km from {want}")
            elif (r.city or "").lower() == (req.get("city") or "bengaluru").lower():
                score += 4
    else:
        score += 12

    cost = estimated_cost(l, period_days)
    if budget_share and cost is not None:
        if cost <= budget_share:
            score += 10 + 10 * (1 - cost / budget_share)
            reasons.append(f"Estimated ₹{cost:,.0f} for {period_days} days, within budget")
        else:
            reasons.append(f"Estimated ₹{cost:,.0f} is above the budget share of ₹{budget_share:,.0f}")
    else:
        score += 10

    if (l.availability or {}).get("start"):
        score += 10
        reasons.append(f"Available {availability_text(l.availability)}")

    if categories and keywords:
        hits = [k for k in keywords if k in text]
        if hits:
            score += 5 * min(1, len(hits) / 3)
            reasons.append(f"Listing details mention {', '.join(hits[:3])}")
    if any(m.media_type == "video" for m in l.media):
        reasons.append("Includes a video walkthrough")
    return round(score, 1), reasons


def published_listings(db: Session) -> list[Listing]:
    stmt = (
        select(Listing)
        .where(Listing.published.is_(True))
        .options(joinedload(Listing.resource).joinedload(Resource.owner), joinedload(Listing.media))
    )
    return list(db.execute(stmt).unique().scalars())


def match_listings(db: Session, req: dict, limit: int = 12, period_days: int = 10) -> list[dict]:
    categories = req.get("categories") or []
    budget = req.get("budget")
    share = budget / max(1, len(categories)) if budget and categories else budget
    results = []
    for l in published_listings(db):
        scored = score_listing(l, req, share, period_days)
        if scored:
            results.append({"listing": l, "score": scored[0], "reasons": scored[1]})
    results.sort(key=lambda x: (-x["score"], estimated_cost(x["listing"], period_days) or 0))
    return results[:limit]
