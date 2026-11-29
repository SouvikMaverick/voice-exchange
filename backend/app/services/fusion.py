from sqlalchemy.orm import Session

from ..domain import AREAS, category_label, haversine_km, hhmm_to_hours
from ..models import BundleItem, Enquiry, Listing, ResourceBundle, User
from .matching import estimated_cost, match_listings


class FusionError(Exception):
    pass


def _overlap(listings: list[Listing]) -> tuple[float | None, list[int] | None]:
    windows = []
    days: set[int] | None = None
    for l in listings:
        av = l.availability or {}
        s, e = hhmm_to_hours(av.get("start")), hhmm_to_hours(av.get("end"))
        if s is None or e is None:
            continue
        windows.append((s, e))
        d = set(av.get("days") or range(7))
        days = d if days is None else days & d
    if len(windows) < len(listings) or not windows:
        return None, None
    return max(0.0, min(e for _, e in windows) - max(s for s, _ in windows)), sorted(days or [])


def _geo(listings: list[Listing]) -> float | None:
    areas = [l.resource.location for l in listings if l.resource.location in AREAS]
    if len(areas) < 2:
        return 0.0 if areas else None
    return max(haversine_km(AREAS[a], AREAS[b]) for i, a in enumerate(areas) for b in areas[i + 1 :])


def _pick(options: dict[str, list[dict]], budget: float | None, period_days: int) -> dict[str, dict]:
    chosen = {cat: opts[0] for cat, opts in options.items() if opts}

    def total() -> float:
        return sum(estimated_cost(c["listing"], period_days) or 0 for c in chosen.values())

    # Swap to cheaper candidates, biggest saving first, until the bundle fits the budget.
    while budget and total() > budget:
        best = None
        for cat, current in chosen.items():
            cur_cost = estimated_cost(current["listing"], period_days) or 0
            for alt in options[cat]:
                saving = cur_cost - (estimated_cost(alt["listing"], period_days) or 0)
                if saving > 0 and (best is None or saving > best[0]):
                    best = (saving, cat, alt)
        if not best:
            break
        chosen[best[1]] = best[2]
    return chosen


def generate_bundle(db: Session, buyer: User, req: dict, period_days: int = 10) -> ResourceBundle:
    categories = [c for c in req.get("categories", []) if c != "other"]
    if not categories:
        raise FusionError("Could not identify which resources are needed. Try describing the business you want to start.")
    budget = req.get("budget")

    options: dict[str, list[dict]] = {}
    for cat in categories:
        sub = {**req, "categories": [cat], "budget": budget}
        options[cat] = match_listings(db, sub, limit=6, period_days=period_days)

    chosen = _pick(options, budget, period_days)
    gaps = [category_label(c) for c in categories if c not in chosen]
    listings = [c["listing"] for c in chosen.values()]
    total = round(sum(estimated_cost(l, period_days) or 0 for l in listings), 2)

    overlap_hours, common_days = _overlap(listings) if listings else (None, None)
    max_km = _geo(listings)

    budget_fit = 1.0 if not budget or total <= budget else max(0.0, 1 - (total - budget) / budget)
    coverage = len(chosen) / len(categories)
    geo_score = 0.5 if max_km is None else (1.0 if max_km <= 5 else max(0.0, 1 - (max_km - 5) / 20))
    overlap_score = 0.5 if overlap_hours is None else min(1.0, overlap_hours / 4)
    feasibility = round(40 * budget_fit + 20 * coverage + 20 * geo_score + 20 * overlap_score, 1)

    notes = []
    if gaps:
        notes.append(f"No published listing found for: {', '.join(gaps)}. These gaps are not filled with guesses.")
    if budget:
        diff = budget - total
        notes.append(
            f"Estimated total ₹{total:,.0f} for {period_days} days is ₹{abs(diff):,.0f} {'under' if diff >= 0 else 'over'} the ₹{budget:,.0f} budget."
        )
    if overlap_hours is not None:
        notes.append(f"All selected resources share about {overlap_hours:.1f} hours of daily availability.")
    elif listings:
        notes.append("Some listings do not state a full availability window; confirm timing with providers.")
    if max_km is not None and len(listings) > 1:
        notes.append(f"Providers are at most {max_km:.1f} km apart.")

    bundle = ResourceBundle(
        buyer_id=buyer.id,
        title=req.get("title") or "Custom Resource Bundle",
        description=(req.get("raw") or "")[:500],
        budget=budget,
        period_days=period_days,
        estimated_total=total,
        feasibility_score=feasibility,
        details={
            "requirements": categories,
            "gaps": gaps,
            "overlap_hours": overlap_hours,
            "common_days": common_days,
            "max_distance_km": max_km,
            "budget_difference": None if not budget else round(budget - total, 2),
            "notes": notes,
            "alternatives": {c: [o["listing"].id for o in opts[1:4]] for c, opts in options.items()},
            "match": {c: {"score": v["score"], "reasons": v["reasons"]} for c, v in chosen.items()},
        },
        status="proposed" if not gaps else "partial",
    )
    for cat, c in chosen.items():
        l = c["listing"]
        status = "compatible" if overlap_hours is None or overlap_hours >= 2 else "limited_overlap"
        if overlap_hours is not None and overlap_hours <= 0:
            status = "no_common_window"
        bundle.items.append(
            BundleItem(listing_id=l.id, requirement=cat, estimated_price=estimated_cost(l, period_days) or 0, availability_status=status)
        )
    db.add(bundle)
    db.commit()
    db.refresh(bundle)
    return bundle


def send_bundle_enquiries(db: Session, bundle: ResourceBundle) -> ResourceBundle:
    for item in bundle.items:
        if item.enquiry_id:
            continue
        enquiry = Enquiry(
            buyer_id=bundle.buyer_id,
            listing_id=item.listing_id,
            bundle_id=bundle.id,
            requirement=f"Part of '{bundle.title}' ({category_label(item.requirement)}) for {bundle.period_days} days",
            proposed_price=item.estimated_price,
        )
        db.add(enquiry)
        db.flush()
        item.enquiry_id = enquiry.id
    bundle.status = "enquiries_sent"
    db.commit()
    return bundle


def refresh_bundle_status(db: Session, bundle_id: int | None) -> None:
    if not bundle_id:
        return
    bundle = db.get(ResourceBundle, bundle_id)
    if not bundle or bundle.status in ("proposed", "partial"):
        return
    statuses = [db.get(Enquiry, i.enquiry_id).status for i in bundle.items if i.enquiry_id]
    if statuses and all(s == "accepted" for s in statuses):
        bundle.status = "all_providers_confirmed"
    elif "declined" in statuses:
        bundle.status = "needs_attention"
    else:
        bundle.status = "enquiries_sent"
    db.commit()
