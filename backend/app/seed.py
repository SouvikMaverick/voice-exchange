"""Synthetic demo data. Run `python -m app.seed --reset` to rebuild the database from scratch."""
import io
import random
import shutil
import sys
from datetime import datetime, timedelta

from PIL import Image, ImageDraw, ImageFont
from sqlalchemy.orm import Session

from .db import Base, SessionLocal, engine
from .domain import AREAS, CATEGORIES
from .models import (
    DemandRecord,
    Enquiry,
    Listing,
    ListingMedia,
    Resource,
    UtilisationBlock,
    User,
)
from .services.media import process_image, storage

PALETTE = {
    "commercial_kitchen": ((124, 58, 237), (30, 27, 75)),
    "cold_storage": ((14, 165, 233), (12, 30, 60)),
    "kitchen_equipment": ((244, 114, 182), (60, 20, 50)),
    "delivery": ((34, 197, 94), (10, 45, 30)),
    "warehouse": ((245, 158, 11), (60, 40, 10)),
    "event_equipment": ((239, 68, 68), (60, 15, 15)),
    "workspace": ((99, 102, 241), (20, 20, 60)),
    "machinery": ((148, 163, 184), (25, 30, 45)),
}

# name, capacity, equipment, facilities, (price_low, price_high, unit), (start, end)
TEMPLATES: dict[str, dict] = {
    "commercial_kitchen": {
        "count": 10,
        "names": ["Shared commercial kitchen", "Cloud kitchen station", "Bakery-ready kitchen", "Multi-cuisine prep kitchen"],
        "capacity": lambda r: f"{r.randint(300, 1200)} sq ft",
        "equipment": ["gas burners", "exhaust hood", "prep counters", "dishwasher", "walk-in freezer", "oven"],
        "facilities": ["FSSAI-licensed premises", "Water and power backup", "Waste disposal"],
        "price": (1800, 3500, "day"),
        "window": [("15:00", "22:00"), ("14:00", "21:00"), ("16:00", "23:00")],
        "areas": ["Jayanagar", "JP Nagar", "Whitefield", "Marathahalli", "Electronic City", "Yelahanka", "Hebbal", "Rajajinagar"],
    },
    "cold_storage": {
        "count": 8,
        "names": ["Walk-in cold room", "Frozen goods storage", "Chilled storage unit"],
        "capacity": lambda r: f"{r.randint(10, 60)} pallets",
        "equipment": ["temperature control", "walk-in cooler", "generator"],
        "facilities": ["24x7 power backup", "CCTV", "Loading dock"],
        "price": (900, 1800, "day"),
        "window": [("06:00", "22:00"), ("08:00", "20:00")],
        "areas": ["Peenya", "Whitefield", "Electronic City", "Yelahanka", "Hebbal", "Marathahalli", "JP Nagar"],
    },
    "kitchen_equipment": {
        "count": 8,
        "names": ["Tandoor and grill set", "Industrial oven and mixer set", "Frying and cooking range set"],
        "capacity": lambda r: f"{r.randint(3, 8)} units",
        "equipment": ["tandoor", "oven", "fryer", "burners"],
        "facilities": ["Pickup or on-site use", "Cleaning included"],
        "price": (800, 1600, "day"),
        "window": [("07:00", "21:00"), ("15:00", "21:00")],
        "areas": ["Jayanagar", "Marathahalli", "Malleshwaram", "Peenya", "Hebbal", "Whitefield", "Rajajinagar"],
    },
    "delivery": {
        "count": 8,
        "names": ["Mini truck (Tata Ace class)", "Refrigerated delivery van", "Bike delivery fleet"],
        "capacity": lambda r: f"{r.choice([500, 750, 1000, 5])} {'kg' if r.random() < 0.7 else 'riders'}",
        "equipment": ["gps tracking", "temperature control"],
        "facilities": ["Driver included", "Insurance cover"],
        "price": (900, 2200, "day"),
        "window": [("08:00", "20:00"), ("16:00", "22:00")],
        "areas": ["Jayanagar", "Whitefield", "Electronic City", "Peenya", "Hebbal", "Yelahanka", "JP Nagar"],
    },
    "warehouse": {
        "count": 8,
        "names": ["Racked warehouse space", "Open floor storage hall", "Pallet storage bay"],
        "capacity": lambda r: f"{r.randint(1500, 12000)} sq ft",
        "equipment": ["storage racks", "forklift", "pallet jack", "loading dock"],
        "facilities": ["Security guard", "CCTV", "Truck access"],
        "price": (22000, 65000, "month"),
        "window": [("07:00", "21:00"), ("06:00", "22:00")],
        "areas": ["Peenya", "Whitefield", "Electronic City", "Yelahanka", "Hebbal", "Marathahalli"],
    },
    "event_equipment": {
        "count": 6,
        "names": ["Chairs and tables set", "Stage and sound system", "Tent and lighting kit"],
        "capacity": lambda r: f"{r.randint(50, 400)} seats",
        "equipment": ["chairs", "tables", "stage", "sound system", "tent"],
        "facilities": ["Setup crew available", "Delivery within city"],
        "price": (3000, 9000, "day"),
        "window": [("08:00", "22:00")],
        "areas": ["Jayanagar", "Malleshwaram", "Rajajinagar", "JP Nagar", "Indiranagar", "Koramangala"],
    },
    "workspace": {
        "count": 6,
        "names": ["Photo and video studio", "Private meeting room", "Co-working desk block"],
        "capacity": lambda r: f"{r.randint(4, 30)} people",
        "equipment": ["wifi", "projector", "air conditioning"],
        "facilities": ["Reception", "Parking", "Tea and coffee"],
        "price": (400, 1200, "hour"),
        "window": [("10:00", "20:00"), ("14:00", "22:00")],
        "areas": ["Indiranagar", "Koramangala", "HSR Layout", "Whitefield", "Jayanagar", "BTM Layout"],
    },
    "machinery": {
        "count": 6,
        "names": ["CNC machining time", "Industrial sewing line", "Printing press slots"],
        "capacity": lambda r: f"{r.randint(1, 6)} machines",
        "equipment": ["cnc machine", "lathe"],
        "facilities": ["Operator available", "Material storage"],
        "price": (600, 1500, "hour"),
        "window": [("18:00", "23:00"), ("06:00", "09:00")],
        "areas": ["Peenya", "Yelahanka", "Electronic City", "Hebbal", "Whitefield"],
    },
}

DEMAND_AREAS = ["Koramangala", "Indiranagar", "HSR Layout", "BTM Layout", "Whitefield", "Jayanagar", "Electronic City", "Hebbal"]


def placeholder(category: str, title: str, area: str, variant: int) -> bytes:
    """Illustrative placeholder image, labelled as a sample so it is never mistaken for a real photo."""
    accent, base = PALETTE.get(category, ((100, 100, 100), (20, 20, 20)))
    w, h = 960, 640
    img = Image.new("RGB", (w, h), base)
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / h
        d.line([(0, y), (w, y)], fill=tuple(int(base[i] + (accent[i] - base[i]) * t * 0.6) for i in range(3)))
    rng = random.Random(f"{category}|{title}|{variant}")
    for _ in range(7):
        x, y = rng.randint(0, w - 200), rng.randint(60, h - 200)
        d.rounded_rectangle([x, y, x + rng.randint(120, 320), y + rng.randint(60, 180)], radius=18, outline=(255, 255, 255), width=3)
    big = ImageFont.load_default(size=44)
    small = ImageFont.load_default(size=26)
    d.text((40, h - 150), title, fill="white", font=big)
    d.text((40, h - 90), f"{area}  |  Sample image {variant + 1}", fill=(230, 230, 255), font=small)
    d.rounded_rectangle([w - 260, 24, w - 24, 72], radius=12, fill=(0, 0, 0))
    d.text((w - 246, 32), "SAMPLE PLACEHOLDER", fill="white", font=small)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=82)
    return buf.getvalue()


def add_listing(
    db: Session,
    owner: User,
    category: str,
    name: str,
    area: str,
    price: float,
    unit: str,
    min_price: float,
    window: tuple[str, str],
    capacity: str,
    equipment: list[str],
    facilities: list[str],
    description: str,
    days: list[int] | None = None,
    images: int = 2,
    published: bool = True,
) -> Listing:
    lat, lng = AREAS[area]
    resource = Resource(
        owner_id=owner.id,
        category=category,
        name=name,
        description=description,
        city="Bengaluru",
        location=area,
        lat=lat,
        lng=lng,
        capacity=capacity,
        price_amount=price,
        price_unit=unit,
        min_price=min_price,
        attributes={"equipment": equipment, "facilities": facilities},
        status="active" if published else "draft",
    )
    listing = Listing(
        resource=resource,
        availability={"days": days or list(range(7)), "start": window[0], "end": window[1]},
        published=published,
    )
    db.add_all([resource, listing])
    db.flush()
    for i in range(images):
        main, thumb, _, _ = process_image(placeholder(category, name, area, i))
        db.add(
            ListingMedia(
                listing_id=listing.id,
                owner_id=owner.id,
                media_type="image",
                storage_key=storage.save(main, "jpg", "images"),
                thumbnail_key=storage.save(thumb, "jpg", "thumbs"),
                original_filename=f"sample-{i + 1}.jpg",
                mime_type="image/jpeg",
                file_size=len(main),
                is_sample=True,
            )
        )
    return listing


def seed_users(db: Session) -> dict[str, User]:
    spec = [
        ("priya", "Priya Nair", "provider", "Koramangala", "+91 98450 10001"),
        ("arjun", "Arjun Mehta", "buyer", "Indiranagar", "+91 98450 10002"),
        ("fatima", "Fatima Foods", "provider", "Koramangala", "+91 98450 10003"),
        ("spice", "Spice Route Kitchens", "provider", "Indiranagar", "+91 98450 10004"),
        ("ravi", "Ravi Cold Chain", "provider", "HSR Layout", "+91 98450 10005"),
        ("meera", "Meera Appliances", "provider", "BTM Layout", "+91 98450 10006"),
        ("swift", "SwiftWheels Logistics", "provider", "Koramangala", "+91 98450 10007"),
        ("karthik", "Karthik Events", "provider", "Jayanagar", "+91 98450 10008"),
        ("anand", "Anand Industries", "provider", "Peenya", "+91 98450 10009"),
        ("suresh", "Suresh Warehousing", "provider", "Whitefield", "+91 98450 10010"),
        ("deepa", "Deepa Spaces", "provider", "Hebbal", "+91 98450 10011"),
    ]
    users = {}
    for key, name, kind, loc, phone in spec:
        u = User(name=name, email=f"{key}@voiceexchange.demo", phone=phone, user_type=kind, location=loc)
        db.add(u)
        users[key] = u
    db.flush()
    return users


def seed_pinned(db: Session, u: dict[str, User]) -> dict[str, Listing]:
    """Hand-tuned listings that make the cloud-kitchen demo bundle total Rs 38,000 for 10 days."""
    L = {}
    L["kitchen_kora"] = add_listing(
        db, u["fatima"], "commercial_kitchen", "Fatima's shared commercial kitchen", "Koramangala", 1500, "day", 1300, ("15:00", "22:00"),
        "650 sq ft", ["gas burners", "exhaust hood", "prep counters", "dishwasher"], ["FSSAI-licensed premises", "Power backup"],
        "Licensed commercial kitchen available after the owner's lunch service. Suitable for cloud kitchen operations.", images=3,
    )
    L["kitchen_indira"] = add_listing(
        db, u["spice"], "commercial_kitchen", "Spice Route premium kitchen", "Indiranagar", 1800, "day", 1400, ("14:00", "22:00"),
        "900 sq ft", ["gas burners", "tandoor", "walk-in freezer", "prep counters"], ["FSSAI-licensed premises", "Dedicated dispatch counter"],
        "Fully equipped premium kitchen with a dispatch counter, ideal for delivery-first brands.", images=3,
    )
    L["cold"] = add_listing(
        db, u["ravi"], "cold_storage", "HSR walk-in cold room", "HSR Layout", 800, "day", 650, ("06:00", "22:00"),
        "20 pallets", ["temperature control", "walk-in cooler"], ["24x7 power backup", "CCTV"],
        "Temperature-controlled walk-in room for chilled ingredients and prepared food.", images=2,
    )
    L["equip"] = add_listing(
        db, u["meera"], "kitchen_equipment", "Industrial cooking equipment set", "BTM Layout", 700, "day", 580, ("15:00", "21:00"),
        "5 units", ["oven", "fryer", "burners", "tandoor"], ["Cleaning included", "Delivery within 8 km"],
        "Industrial oven, fryer and burner set that can be delivered to a partner kitchen.", images=2,
    )
    L["van"] = add_listing(
        db, u["swift"], "delivery", "Koramangala delivery van with driver", "Koramangala", 800, "day", 650, ("16:00", "22:00"),
        "750 kg", ["gps tracking"], ["Driver included", "Insurance cover"],
        "Evening delivery van with driver for last-mile food delivery.", images=2,
    )
    return L


def seed_random(db: Session, users: dict[str, User], rng: random.Random) -> None:
    providers = [u for k, u in users.items() if k not in ("arjun",)]
    for category, t in TEMPLATES.items():
        for i in range(t["count"]):
            area = t["areas"][i % len(t["areas"])]
            owner = rng.choice(providers)
            lo, hi, unit = t["price"]
            price = round(rng.uniform(lo, hi) / 50) * 50
            base = rng.choice(t["names"])
            equipment = rng.sample(t["equipment"], k=min(len(t["equipment"]), rng.randint(2, 4)))
            add_listing(
                db, owner, category, f"{base} - {area}", area, price, unit, round(price * rng.uniform(0.82, 0.92) / 50) * 50,
                rng.choice(t["window"]), t["capacity"](rng), equipment, rng.sample(t["facilities"], k=2),
                f"{base} in {area}. Includes {', '.join(equipment)}. Contact for access conditions and trial slots.",
            )


def seed_priya(db: Session, priya: User) -> None:
    """Provider with unused capacity but no listing, so Invisible Inventory has something to discover."""
    lat, lng = AREAS["Koramangala"]
    specs = [
        ("commercial_kitchen", "Priya's Cloud Kitchen", 1500, "day", 1300, "700 sq ft", ["gas burners", "exhaust hood", "prep counters"],
         [(d, 8, 15, "Lunch production") for d in range(6)] + [(d, 20, 22, "Cleaning and prep") for d in range(6)]),
        ("warehouse", "Priya's dry storage room", 12000, "month", 10000, "800 sq ft", ["storage racks"],
         [(d, 9, 17, "Own stock handling") for d in range(5)]),
    ]
    for cat, name, price, unit, floor, cap, eq, blocks in specs:
        r = Resource(
            owner_id=priya.id, category=cat, name=name, city="Bengaluru", location="Koramangala", lat=lat, lng=lng,
            capacity=cap, price_amount=price, price_unit=unit, min_price=floor, attributes={"equipment": eq}, status="active",
            description=f"{name}. Not yet listed on the marketplace.",
        )
        db.add(r)
        db.flush()
        for day, s, e, label in blocks:
            db.add(UtilisationBlock(resource_id=r.id, weekday=day, start_hour=s, end_hour=e, label=label))


def seed_utilisation(db: Session, rng: random.Random) -> None:
    """Synthetic busy blocks for published resources so platform-wide idle capacity is non-trivial."""
    for r in db.query(Resource).filter(Resource.status == "active").all():
        if db.query(UtilisationBlock).filter_by(resource_id=r.id).first():
            continue
        start = rng.choice([8, 9, 10])
        end = start + rng.choice([4, 5, 6])
        for day in range(rng.choice([5, 6, 7])):
            db.add(UtilisationBlock(resource_id=r.id, weekday=day, start_hour=start, end_hour=end, label="Owner use"))


def seed_demand(db: Session, rng: random.Random) -> None:
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    hot = {("commercial_kitchen", "Koramangala"): (6, 0.09), ("commercial_kitchen", "HSR Layout"): (5, 0.10),
           ("commercial_kitchen", "Indiranagar"): (5, 0.07), ("cold_storage", "HSR Layout"): (3, 0.05),
           ("delivery", "Koramangala"): (3, 0.04)}
    for cat in CATEGORIES:
        if cat == "other":
            continue
        for area in DEMAND_AREAS:
            base, growth = hot.get((cat, area), (rng.uniform(0.8, 3.0), rng.uniform(-0.01, 0.015)))
            supply = rng.randint(1, 3)
            for back in range(90, -1, -1):
                day = today - timedelta(days=back)
                mean = max(0.2, base + growth * (90 - back) * (base / 4)) * (1.25 if day.weekday() >= 4 else 1.0)
                count = max(0, round(rng.gauss(mean, mean ** 0.5)))
                db.add(
                    DemandRecord(
                        category=cat, location=area, demand_count=count, supply_count=supply,
                        demand_score=round(count / (supply + 1), 2), recorded_at=day,
                    )
                )


def seed_enquiries(db: Session, users: dict[str, User], pinned: dict[str, Listing]) -> None:
    db.add(Enquiry(buyer_id=users["arjun"].id, listing_id=pinned["kitchen_indira"].id,
                   requirement="Evening slots for a 10-day cloud kitchen pilot", proposed_price=None))
    db.add(Enquiry(buyer_id=users["arjun"].id, listing_id=pinned["cold"].id,
                   requirement="Chilled storage for pilot ingredients", proposed_price=None))


def seed_all(db: Session) -> None:
    rng = random.Random(42)
    users = seed_users(db)
    pinned = seed_pinned(db, users)
    seed_random(db, users, rng)
    seed_priya(db, users["priya"])
    db.flush()
    seed_utilisation(db, rng)
    seed_demand(db, rng)
    seed_enquiries(db, users, pinned)
    db.commit()


def reset() -> None:
    Base.metadata.drop_all(engine)
    for sub in ("images", "thumbs", "frames", "videos"):
        shutil.rmtree(storage.root / sub, ignore_errors=True)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed_all(db)


if __name__ == "__main__":
    if "--reset" in sys.argv:
        reset()
        print("Database reset and seeded.")
    else:
        Base.metadata.create_all(engine)
        with SessionLocal() as db:
            if db.query(User).count():
                print("Database already seeded. Use --reset to rebuild.")
            else:
                seed_all(db)
                print("Seeded.")
