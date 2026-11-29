import math

CATEGORIES: dict[str, str] = {
    # Business & Commercial
    "commercial_kitchen": "Commercial Kitchen",
    "cold_storage": "Cold Storage",
    "kitchen_equipment": "Kitchen Equipment",
    "warehouse": "Warehouse",
    "workspace": "Workspace & Studio",
    "machinery": "Machinery & Production",
    # Vehicles & Logistics
    "delivery": "Delivery & Vehicles",
    "cars": "Cars",
    "two_wheeler": "Two-Wheelers",
    # Events & Entertainment
    "event_equipment": "Event Equipment",
    # Real Estate
    "apartments": "Apartments",
    "commercial_property": "Commercial Property",
    "land": "Land",
    # Retail & Products
    "products": "Products",
    "shelf_inventory": "Shelf Inventory",
    "retail_space": "Retail Space",
    # Other
    "other": "Other",
}

# Approximate area centroids for distance scoring and the map.
AREAS: dict[str, tuple[float, float]] = {
    "Koramangala": (12.9352, 77.6245),
    "Indiranagar": (12.9719, 77.6412),
    "HSR Layout": (12.9116, 77.6474),
    "BTM Layout": (12.9166, 77.6101),
    "Jayanagar": (12.9250, 77.5938),
    "JP Nagar": (12.9063, 77.5857),
    "Whitefield": (12.9698, 77.7500),
    "Marathahalli": (12.9591, 77.6974),
    "Electronic City": (12.8452, 77.6602),
    "Yelahanka": (13.1007, 77.5963),
    "Hebbal": (13.0358, 77.5970),
    "Peenya": (13.0285, 77.5197),
    "Rajajinagar": (12.9915, 77.5520),
    "Malleshwaram": (13.0035, 77.5643),
    "Bommanahalli": (12.9081, 77.6238),
}

AREA_ALIASES: dict[str, str] = {
    "koramangala": "Koramangala",
    "कोरमंगला": "Koramangala",
    "indiranagar": "Indiranagar",
    "इंदिरानगर": "Indiranagar",
    "इंदिरा नगर": "Indiranagar",
    "hsr": "HSR Layout",
    "एचएसआर": "HSR Layout",
    "btm": "BTM Layout",
    "jayanagar": "Jayanagar",
    "jp nagar": "JP Nagar",
    "whitefield": "Whitefield",
    "व्हाइटफील्ड": "Whitefield",
    "marathahalli": "Marathahalli",
    "माराथहल्ली": "Marathahalli",
    "मराठहल्ली": "Marathahalli",
    "electronic city": "Electronic City",
    "yelahanka": "Yelahanka",
    "hebbal": "Hebbal",
    "peenya": "Peenya",
    "rajajinagar": "Rajajinagar",
    "malleshwaram": "Malleshwaram",
    "bommanahalli": "Bommanahalli",
}

CITY_ALIASES = {"bengaluru": "Bengaluru", "bangalore": "Bengaluru", "बेंगलुरु": "Bengaluru", "बैंगलोर": "Bengaluru", "बेंगलूरु": "Bengaluru"}

# Order matters: more specific categories are checked before broader ones.
CATEGORY_KEYWORDS: list[tuple[str, list[str]]] = [
    # Cold Storage
    ("cold_storage", ["cold storage", "cold room", "refrigerat", "freezer", "chiller", "fridge", "कोल्ड", "फ्रिज", "फ्रीजर"]),
    # Kitchen Equipment
    ("kitchen_equipment", ["oven", "tandoor", "mixer", "fryer", "burner", "cooking equipment", "kitchen equipment", "grinder", "cooking range", "ओवन", "तंदूर"]),
    # Commercial Kitchen
    ("commercial_kitchen", ["kitchen", "rasoi", "cloud kitchen", "किचन", "रसोई"]),
    # Vehicles & Logistics
    ("cars", ["car", "suv", "sedan", "hatchback", "vehicle for sale", "कार", "गाडी", "कार किराए", "वाहन"]),
    ("two_wheeler", ["bike", "motorcycle", "scooter", "auto-rickshaw", "auto", "बाइक", "स्कूटर", "ऑटो"]),
    ("delivery", ["truck", "van ", "tempo", "delivery", "rider", "lorry", "ट्रक", "गाड़ी", "डिलीवरी"]),
    # Warehousing & Storage
    ("warehouse", ["warehouse", "godown", "storage space", "pallet", "rack", "गोदाम", "वेयरहाउस"]),
    # Event Equipment
    ("event_equipment", ["chairs", "tables", "tent", "stage", "sound system", "event", "furniture", "pandal", "कुर्सी", "टेंट"]),
    # Workspace & Studios
    ("workspace", ["office", "desk", "coworking", "co-working", "meeting", "meeting room", "studio", "workspace", "ऑफिस", "स्टूडियो", "मीटिंग"]),
    # Machinery & Production
    ("machinery", ["machine", "cnc", "lathe", "factory", "press", "printing", "production", "मशीन", "फैक्ट्री"]),
    # Real Estate - Apartments
    ("apartments", ["apartment", "flat", "1bhk", "2bhk", "3bhk", "flat for rent", "apartment for rent", "apartment for lease", "फ्लैट", "अपार्टमेंट"]),
    # Real Estate - Commercial Property
    ("commercial_property", ["commercial property", "office building", "commercial space", "showroom", "कमर्शियल स्पेस", "शोरूम"]),
    # Real Estate - Land
    ("land", ["land", "plot", "agricultural land", "land for sale", "जमीन", "प्लॉट", "कृषि भूमि"]),
    # Retail & Products
    ("shelf_inventory", ["shelf", "inventory", "stock", "wholesale", "bulk", "distributor", "shelf inventory", "शेल्फ", "स्टॉक", "इन्वेंटरी"]),
    ("products", ["product", "item", "goods", "merchandise", "selling", "products for sale", "sofa", "couch", "mattress", "wardrobe", "almirah", "उत्पाद", "सामान", "वस्तु", "सोफा", "अलमारी", "गद्दा"]),
    ("retail_space", ["retail space", "retail shop", "shop", "store", "retail outlet", "दुकान", "रिटेल स्पेस"]),
]

# Business intents decomposed into the resource categories they need.
INTENT_TEMPLATES: dict[str, dict] = {
    "cloud_kitchen": {
        "keywords": ["cloud kitchen", "क्लाउड किचन", "food business", "start a kitchen", "delivery kitchen", "ghost kitchen"],
        "title": "Cloud Kitchen Setup",
        "requirements": ["commercial_kitchen", "cold_storage", "kitchen_equipment", "delivery"],
    },
    "pop_up_event": {
        "keywords": ["pop-up", "popup", "pop up", "exhibition", "wedding", "event setup"],
        "title": "Event Setup",
        "requirements": ["event_equipment", "workspace", "delivery"],
    },
    "ecommerce_fulfilment": {
        "keywords": ["ecommerce", "e-commerce", "fulfilment", "fulfillment", "online store", "dropship"],
        "title": "E-commerce Fulfilment Setup",
        "requirements": ["warehouse", "delivery", "workspace"],
    },
    "retail_store": {
        "keywords": ["retail store", "open a shop", "retail business", "दुकान", "रिटेल बिजनेस"],
        "title": "Retail Store Setup",
        "requirements": ["retail_space", "products", "shelf_inventory"],
    },
    "automotive_rental": {
        "keywords": ["car rental", "rental business", "vehicle rental", "fleet", "कार किराए", "वाहन किराए"],
        "title": "Automotive Rental Setup",
        "requirements": ["cars", "two_wheeler", "warehouse"],
    },
    "rental_property": {
        "keywords": ["rent out apartment", "property rental", "lease apartment", "फ्लैट किराए", "प्रॉपर्टी"],
        "title": "Property Rental Setup",
        "requirements": ["apartments", "commercial_property"],
    },
}

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def category_label(category: str) -> str:
    return CATEGORIES.get(category, category.replace("_", " ").title())


def daily_rate(amount: float | None, unit: str, hours_per_day: float = 5.0) -> float | None:
    """Normalise a price to a per-day equivalent so bundles can be summed."""
    if amount is None:
        return None
    unit = (unit or "day").lower()
    if unit == "hour":
        return amount * hours_per_day
    if unit == "week":
        return amount / 7
    if unit == "month":
        return amount / 30
    return amount  # day, trip, flat


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    r = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def hhmm_to_hours(value: str | None) -> float | None:
    if not value:
        return None
    try:
        h, m = value.split(":")
        return int(h) + int(m) / 60
    except ValueError:
        return None


def hours_to_hhmm(hours: float) -> str:
    return f"{int(hours):02d}:{int(round((hours % 1) * 60)):02d}"
