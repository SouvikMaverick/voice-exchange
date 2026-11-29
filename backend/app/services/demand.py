from collections import defaultdict
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..domain import CATEGORIES, category_label
from ..models import DemandRecord, Listing, Resource

DISCLAIMER = (
    "Demonstration data: demand history is synthetic and forecasts are simple trend extrapolations, "
    "not verified market predictions."
)


def _moving_average(values: list[float], window: int = 7) -> list[float]:
    out = []
    for i in range(len(values)):
        chunk = values[max(0, i - window + 1) : i + 1]
        out.append(round(sum(chunk) / len(chunk), 2))
    return out


def _linear_fit(values: list[float]) -> tuple[float, float]:
    n = len(values)
    if n < 2:
        return 0.0, values[0] if values else 0.0
    xs = range(n)
    mx, my = (n - 1) / 2, sum(values) / n
    denom = sum((x - mx) ** 2 for x in xs) or 1
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, values)) / denom
    return slope, my - slope * mx


def live_supply(db: Session) -> dict[tuple[str, str | None], int]:
    rows = db.execute(
        select(Resource.category, Resource.location, func.count(Listing.id))
        .join(Listing, Listing.resource_id == Resource.id)
        .where(Listing.published.is_(True))
        .group_by(Resource.category, Resource.location)
    ).all()
    return {(c, loc): n for c, loc, n in rows}


def overview(db: Session, category: str = "commercial_kitchen") -> dict:
    latest = db.execute(select(func.max(DemandRecord.recorded_at))).scalar()
    if latest is None:
        return {"synthetic": True, "disclaimer": DISCLAIMER, "empty": True}

    d30, d60 = latest - timedelta(days=30), latest - timedelta(days=60)
    rows = db.execute(select(DemandRecord).where(DemandRecord.recorded_at > d60)).scalars().all()
    supply = live_supply(db)

    cat_recent, cat_prior = defaultdict(float), defaultdict(float)
    loc_recent: dict[tuple[str, str], float] = defaultdict(float)
    daily: dict[str, dict] = defaultdict(lambda: defaultdict(float))
    for r in rows:
        if r.recorded_at > d30:
            cat_recent[r.category] += r.demand_count
            loc_recent[(r.category, r.location)] += r.demand_count
        else:
            cat_prior[r.category] += r.demand_count
        daily[r.category][r.recorded_at.date().isoformat()] += r.demand_count

    live_by_cat: dict[str, int] = defaultdict(int)
    for (c, _), n in supply.items():
        live_by_cat[c] += n

    categories = []
    for c, demand in cat_recent.items():
        prior = cat_prior.get(c, 0)
        growth = round((demand - prior) / prior * 100, 1) if prior else None
        categories.append(
            {
                "category": c,
                "label": category_label(c),
                "demand_30d": int(demand),
                "growth_pct": growth,
                "live_listings": live_by_cat.get(c, 0),
                "demand_per_listing": round(demand / max(1, live_by_cat.get(c, 0)), 1),
            }
        )
    categories.sort(key=lambda x: -x["demand_30d"])

    opportunities = []
    for (c, loc), demand in loc_recent.items():
        listings_here = supply.get((c, loc), 0)
        opportunities.append(
            {
                "category": c,
                "label": category_label(c),
                "location": loc,
                "demand_30d": int(demand),
                "live_listings": listings_here,
                "demand_supply_ratio": round(demand / (listings_here + 1), 1),
            }
        )
    opportunities.sort(key=lambda x: -x["demand_supply_ratio"])
    opportunities = opportunities[:10]

    if category not in CATEGORIES:
        category = categories[0]["category"] if categories else "commercial_kitchen"
    days = sorted(daily[category])[-60:]
    values = [daily[category][d] for d in days]
    ma = _moving_average(values)
    slope, intercept = _linear_fit(ma[-30:])
    horizon = 14
    base_n = len(ma[-30:])
    forecast_vals = [max(0.0, round(intercept + slope * (base_n + i), 2)) for i in range(horizon)]
    last_day = latest.date()
    series = [{"date": d, "demand": v, "moving_avg": m, "forecast": None} for d, v, m in zip(days, values, ma)]
    for i, f in enumerate(forecast_vals, start=1):
        series.append({"date": (last_day + timedelta(days=i)).isoformat(), "demand": None, "moving_avg": None, "forecast": f})

    forecast_cards = []
    for entry in categories[:4]:
        vals = [daily[entry["category"]][d] for d in sorted(daily[entry["category"]])[-30:]]
        s, i0 = _linear_fit(_moving_average(vals))
        nxt = sum(max(0.0, i0 + s * (len(vals) + k)) for k in range(14))
        last14 = sum(vals[-14:])
        forecast_cards.append(
            {
                "category": entry["category"],
                "label": entry["label"],
                "next_14d_estimate": round(nxt),
                "last_14d_actual": int(last14),
                "change_pct": round((nxt - last14) / last14 * 100, 1) if last14 else None,
            }
        )

    recommendations = [
        f"{o['label']} in {o['location']}: {o['demand_30d']} requests in 30 days against {o['live_listings']} live listing(s). "
        "Providers with idle capacity here could list it."
        for o in opportunities[:3]
    ]
    return {
        "synthetic": True,
        "disclaimer": DISCLAIMER,
        "as_of": latest.date().isoformat(),
        "categories": categories,
        "opportunities": opportunities,
        "selected_category": category,
        "selected_label": category_label(category),
        "series": series,
        "trend_slope_per_day": round(slope, 3),
        "forecast_cards": forecast_cards,
        "recommendations": recommendations,
    }
