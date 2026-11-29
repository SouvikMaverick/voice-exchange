from sqlalchemy import select
from sqlalchemy.orm import Session

from ..domain import DAYS, category_label, daily_rate, hhmm_to_hours, hours_to_hhmm
from ..models import Listing, Resource, UtilisationBlock

DAY_START, DAY_END = 6.0, 22.0  # hours a resource could realistically be rented out
ASSUMED_OCCUPANCY = 0.35  # share of idle hours expected to convert into paid use (demo assumption)
HOURS_PER_DAY_EQUIV = 8.0


def _subtract(windows: list[tuple[float, float]], cut: tuple[float, float]) -> list[tuple[float, float]]:
    out = []
    for s, e in windows:
        if cut[1] <= s or cut[0] >= e:
            out.append((s, e))
            continue
        if cut[0] > s:
            out.append((s, cut[0]))
        if cut[1] < e:
            out.append((cut[1], e))
    return out


def idle_windows(db: Session, resource: Resource) -> dict[int, list[tuple[float, float]]]:
    blocks = db.execute(select(UtilisationBlock).where(UtilisationBlock.resource_id == resource.id)).scalars().all()
    listed = db.execute(
        select(Listing).where(Listing.resource_id == resource.id, Listing.published.is_(True))
    ).scalars().all()
    result: dict[int, list[tuple[float, float]]] = {}
    for day in range(7):
        windows = [(DAY_START, DAY_END)]
        for b in blocks:
            if b.weekday == day:
                windows = _subtract(windows, (b.start_hour, b.end_hour))
        for l in listed:
            av = l.availability or {}
            s, e = hhmm_to_hours(av.get("start")), hhmm_to_hours(av.get("end"))
            if s is not None and e is not None and day in (av.get("days") or range(7)):
                windows = _subtract(windows, (s, e))
        result[day] = [(s, e) for s, e in windows if e - s >= 1]
    return result


def hourly_rate(resource: Resource) -> float | None:
    if resource.price_amount is None:
        return None
    if resource.price_unit == "hour":
        return resource.price_amount
    rate = daily_rate(resource.price_amount, resource.price_unit)
    return None if rate is None else rate / HOURS_PER_DAY_EQUIV


def analyse_resource(db: Session, resource: Resource) -> dict | None:
    windows = idle_windows(db, resource)
    weekly_idle = sum(e - s for ws in windows.values() for s, e in ws)
    if weekly_idle <= 0:
        return None

    groups: dict[tuple[float, float], list[int]] = {}
    for day, ws in windows.items():
        if ws:
            longest = max(ws, key=lambda w: w[1] - w[0])
            groups.setdefault(longest, []).append(day)
    (start, end), days = max(groups.items(), key=lambda kv: (kv[0][1] - kv[0][0]) * len(kv[1]))

    rate = hourly_rate(resource)
    monthly_hours = weekly_idle * 4.3
    revenue = round(monthly_hours * rate * ASSUMED_OCCUPANCY) if rate else None
    label = category_label(resource.category).lower()
    day_span = f"{DAYS[days[0]]}–{DAYS[days[-1]]}" if len(days) > 1 else DAYS[days[0]]
    return {
        "resource_id": resource.id,
        "name": resource.name,
        "category": resource.category,
        "category_label": category_label(resource.category),
        "location": resource.location,
        "idle_hours_per_week": round(weekly_idle, 1),
        "idle_hours_per_day_typical": round(end - start, 1),
        "windows": {DAYS[d]: [[hours_to_hhmm(s), hours_to_hhmm(e)] for s, e in ws] for d, ws in windows.items()},
        "potential_monthly_revenue": revenue,
        "suggestion": {
            "availability": {"days": days, "start": hours_to_hhmm(start), "end": hours_to_hhmm(end)},
            "headline": (
                f"You have {end - start:.0f} hours of unused {label} capacity on {day_span} "
                f"({hours_to_hhmm(start)}–{hours_to_hhmm(end)}). Would you like to list this availability?"
            ),
        },
    }


def overview(db: Session, owner_id: int) -> dict:
    resources = db.execute(
        select(Resource)
        .where(Resource.owner_id == owner_id, Resource.status == "active")
        .where(Resource.id.in_(select(UtilisationBlock.resource_id)))  # only resources with a known schedule
    ).scalars().all()
    items = [a for r in resources if (a := analyse_resource(db, r))]
    return {
        "total_idle_hours_per_week": round(sum(i["idle_hours_per_week"] for i in items), 1),
        "resources_with_idle_capacity": len(items),
        "potential_monthly_revenue": sum(i["potential_monthly_revenue"] or 0 for i in items),
        "items": sorted(items, key=lambda i: -i["idle_hours_per_week"]),
        "assumptions": {
            "synthetic_schedules": True,
            "bookable_hours": f"{hours_to_hhmm(DAY_START)}–{hours_to_hhmm(DAY_END)}",
            "assumed_occupancy": ASSUMED_OCCUPANCY,
            "note": "Utilisation schedules are synthetic demo data; revenue is an estimate, not a forecast.",
        },
    }


def create_draft_listing(db: Session, resource: Resource, availability: dict) -> Listing:
    """Creates an UNPUBLISHED draft; the provider must review and publish it."""
    listing = Listing(resource_id=resource.id, availability=availability, published=False)
    db.add(listing)
    db.commit()
    db.refresh(listing)
    return listing
