"""Rule-based understanding used when no AI key is configured or the AI call fails."""
import re

from ...domain import AREA_ALIASES, CATEGORY_KEYWORDS, CITY_ALIASES, INTENT_TEMPLATES, category_label

CURRENCY_RE = re.compile(
    r"(?:₹|rs\.?|inr)\s*([\d,]+(?:\.\d+)?)\s*(k|thousand|lakh|lac|हज़ार|हजार|लाख)?"
    r"|([\d,]+(?:\.\d+)?)\s*(k|thousand|lakh|lac|हज़ार|हजार|लाख)?\s*(?:rupees|rupee|रुपये|रुपए|रुपया)",
    re.IGNORECASE,
)
TIME_TOKEN = r"(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)"
RANGE_RE = re.compile(TIME_TOKEN + r"\s*(?:to|-|–|till|until|se|से)\s*" + TIME_TOKEN, re.IGNORECASE)
AFTER_RE = re.compile(r"(?:after|from|starting|starts at|available at)\s+" + TIME_TOKEN, re.IGNORECASE)
BEFORE_RE = re.compile(r"(?:until|till|before|upto|up to)\s+" + TIME_TOKEN, re.IGNORECASE)
HINDI_AFTER_RE = re.compile(r"(\d{1,2})\s*बजे\s*(?:के\s*बाद)")
HINDI_RANGE_RE = re.compile(r"(\d{1,2})\s*बजे\s*से\s*(\d{1,2})\s*बजे\s*तक")
CAPACITY_RE = re.compile(
    r"(\d[\d,]*(?:\.\d+)?)\s*(sq\.?\s*ft\.?|sqft|square\s*feet|square\s*foot|sq\.?\s*m|seats|people|kg|tons?|tonnes?|pallets|litres|liters|chairs|units|workstations)",
    re.IGNORECASE,
)

UNIT_WORDS = {
    "hour": ["hour", "hr", "घंटा", "घंटे"],
    "day": ["day", "daily", "दिन", "रोज़", "रोज"],
    "week": ["week", "हफ्ता", "सप्ताह"],
    "month": ["month", "महीना", "महीने"],
    "trip": ["trip", "ट्रिप", "चक्कर"],
}

EQUIPMENT_VOCAB = [
    "gas burners", "burners", "tandoor", "refrigerator", "walk-in freezer", "walk-in cooler", "freezer", "oven",
    "exhaust hood", "dishwasher", "prep counters", "workstations", "storage racks", "racks", "forklift",
    "pallet jack", "loading dock", "generator", "air conditioning", "wifi", "cctv", "projector", "sound system",
    "cnc machine", "lathe", "stage", "tent", "chairs", "tables", "gps tracking", "temperature control",
]


def is_hindi(text: str) -> bool:
    return bool(re.search(r"[\u0900-\u097F]", text))


def _to_24h(h: str, m: str | None, meridiem: str) -> str:
    hour = int(h) % 12
    if meridiem.lower().startswith("p"):
        hour += 12
    return f"{hour:02d}:{int(m or 0):02d}"


def extract_amounts(text: str) -> list[tuple[float, int, int]]:
    out = []
    for m in CURRENCY_RE.finditer(text):
        raw = m.group(1) or m.group(3)
        suffix = (m.group(2) or m.group(4) or "").lower()
        try:
            value = float(raw.replace(",", ""))
        except ValueError:
            continue
        if suffix in ("k", "thousand", "हज़ार", "हजार"):
            value *= 1000
        elif suffix in ("lakh", "lac", "लाख"):
            value *= 100000
        out.append((value, m.start(), m.end()))
    return out


def detect_unit(text: str, after: int) -> str | None:
    window = text[after : after + 30].lower()
    for unit, words in UNIT_WORDS.items():
        if any(w in window for w in words):
            return unit
    return None


def detect_categories(text: str) -> list[str]:
    """Return every matched category; matched keywords are blanked so broader ones don't double count."""
    lowered = text.lower()
    found: list[str] = []
    for category, words in CATEGORY_KEYWORDS:
        for w in words:
            if w in lowered:
                if category not in found:
                    found.append(category)
                lowered = lowered.replace(w, " ")
    return found


def detect_area(text: str) -> str | None:
    lowered = text.lower()
    for alias, area in AREA_ALIASES.items():
        if alias in lowered:
            return area
    return None


def detect_city(text: str) -> str | None:
    lowered = text.lower()
    for alias, city in CITY_ALIASES.items():
        if alias in lowered:
            return city
    return None


def _parse_days(text: str) -> list[int] | None:
    lowered = text.lower()
    if "weekday" in lowered:
        return [0, 1, 2, 3, 4]
    if "weekend" in lowered:
        return [5, 6]
    if re.search(r"\b(daily|every day|everyday|all days|7 days)\b", lowered) or "रोज" in lowered:
        return [0, 1, 2, 3, 4, 5, 6]
    return None


def _parse_availability(text: str) -> tuple[dict, dict | None]:
    availability: dict = {}
    operating: dict | None = None

    for m in RANGE_RE.finditer(text):
        start = _to_24h(m.group(1), m.group(2), m.group(3))
        end = _to_24h(m.group(4), m.group(5), m.group(6))
        context = text[max(0, m.start() - 45) : m.start()].lower()
        if re.search(r"operat|open|working|runs|used|busy|own use|my use", context):
            operating = operating or {"start": start, "end": end}
        elif not availability:
            availability = {"start": start, "end": end}

    if not availability.get("start"):
        range_spans = [(m.start(), m.end()) for m in RANGE_RE.finditer(text)]
        m = next((x for x in AFTER_RE.finditer(text) if not any(s <= x.end() <= e for s, e in range_spans)), None)
        if m:
            availability["start"] = _to_24h(m.group(1), m.group(2), m.group(3))
        else:
            hm = HINDI_AFTER_RE.search(text)
            if hm:
                hour = int(hm.group(1))
                availability["start"] = f"{hour + 12 if hour <= 6 else hour:02d}:00"
    if availability.get("start") and not availability.get("end"):
        m = BEFORE_RE.search(text)
        if m:
            availability["end"] = _to_24h(m.group(1), m.group(2), m.group(3))

    hr = HINDI_RANGE_RE.search(text)
    if hr and not availability:
        a, b = int(hr.group(1)), int(hr.group(2))
        availability = {"start": f"{a + 12 if a <= 6 else a:02d}:00", "end": f"{b + 12 if b <= 6 else b:02d}:00"}

    days = _parse_days(text)
    if days:
        availability["days"] = days
    return availability, operating


def parse_listing_text(text: str) -> dict:
    """Extract only what the speaker actually said; unknown fields are omitted."""
    result: dict = {}
    if not text or not text.strip():
        return result

    cats = detect_categories(text)
    if cats:
        result["category"] = cats[0]
    area = detect_area(text)
    if area:
        result["location"] = area
    city = detect_city(text)
    if city:
        result["city"] = city

    amounts = extract_amounts(text)
    if amounts:
        value, _, end = amounts[0]
        result["price_amount"] = value
        unit = detect_unit(text, end)
        if unit:
            result["price_unit"] = unit
    else:
        # Speech recognisers often drop the currency symbol: "1500 per day".
        bare = re.search(r"(\d[\d,]{2,})\s*(?:per|/|a|प्रति)\s*(hour|day|week|month|trip|घंटा|दिन|महीना)", text, re.IGNORECASE)
        if bare:
            result["price_amount"] = float(bare.group(1).replace(",", ""))
            result["price_unit"] = detect_unit(bare.group(2), 0) or "day"

    cap = CAPACITY_RE.search(text)
    if cap:
        unit_text = re.sub(r"\s+", " ", cap.group(2))
        result["capacity"] = f"{cap.group(1)} {unit_text}"

    availability, operating = _parse_availability(text)
    if availability:
        result["availability"] = availability
    if operating:
        result["operating_hours"] = operating

    lowered = text.lower()
    equipment = []
    for item in EQUIPMENT_VOCAB:
        if item in lowered and not any(item in e for e in equipment):
            equipment.append(item)
    if equipment:
        result["equipment"] = equipment

    if result.get("category"):
        label = category_label(result["category"])
        result["name"] = f"{label} in {area}" if area else label
    result["description"] = text.strip()
    return result


def parse_requirement(text: str) -> dict:
    lowered = text.lower()
    intent = None
    for key, tpl in INTENT_TEMPLATES.items():
        if any(k in lowered for k in tpl["keywords"]):
            intent = key
            break

    categories = list(INTENT_TEMPLATES[intent]["requirements"]) if intent else detect_categories(text)

    amounts = extract_amounts(text)
    budget = None
    if amounts:
        idx = lowered.find("budget")
        if idx >= 0:
            after = [a for a in amounts if a[1] >= idx]
            budget = (after[0] if after else amounts[0])[0]
        else:
            budget = amounts[0][0]
    else:
        m = re.search(r"budget\D{0,15}([\d,]{4,})", lowered)
        if m:
            budget = float(m.group(1).replace(",", ""))

    return {
        "intent": intent,
        "title": INTENT_TEMPLATES[intent]["title"] if intent else None,
        "budget": budget,
        "location": detect_area(text),
        "city": detect_city(text),
        "categories": categories,
        "keywords": [w for w in re.findall(r"[a-zA-Z]{4,}", lowered)][:12],
    }
