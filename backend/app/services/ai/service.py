"""High-level AI operations. Rules run first; the LLM (when available) refines but never blocks."""
import io
import logging
import re
from collections import Counter

from PIL import Image

from ...domain import AREAS, CATEGORIES
from . import fallback
from .gemini import AIUnavailable, generate_json
from ..category_detector import categorize_text, build_category_aware_prompt, get_category_guidance

log = logging.getLogger("voice_exchange.ai")

CATEGORY_LIST = ", ".join(CATEGORIES)
HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

REQUIRED_FIELDS = {
    "category": "What type of resource is this (kitchen, warehouse, vehicle, equipment, apartment, product...)?",
    "location": "Which area of the city is it in?",
    "price_amount": "What price do you want, and is it per hour, day, week or month?",
    "availability": "Which time window is it available (for example 3 PM to 10 PM), and on which days?",
}


def _clean_listing_fields(data: dict) -> dict:
    out: dict = {}
    if data.get("category") in CATEGORIES and data["category"] != "other":
        out["category"] = data["category"]
    for key in ("name", "description", "location", "city", "capacity", "access_conditions", "duration", "contact_preferences"):
        v = data.get(key)
        if isinstance(v, str) and v.strip():
            out[key] = v.strip()
    try:
        if data.get("price_amount") is not None:
            price = float(data["price_amount"])
            if price >= 0:
                out["price_amount"] = price
    except (TypeError, ValueError):
        pass
    if data.get("price_unit") in ("hour", "day", "week", "month", "trip"):
        out["price_unit"] = data["price_unit"]
    for key in ("availability", "operating_hours"):
        a = data.get(key)
        if isinstance(a, dict):
            clean = {k: a[k] for k in ("start", "end") if isinstance(a.get(k), str) and HHMM.match(a[k])}
            days = a.get("days")
            if isinstance(days, list) and all(isinstance(d, int) and 0 <= d <= 6 for d in days) and days:
                clean["days"] = days
            if clean:
                out[key] = clean
    for key in ("equipment", "facilities"):
        v = data.get(key)
        if isinstance(v, list):
            items = [str(i).strip() for i in v if str(i).strip()]
            if items:
                out[key] = items[:15]
    return out


def _detect_language(text: str) -> str:
    """Detect if text is in Hindi or English."""
    if not text.strip():
        return "en"
    
    # Check for Devanagari characters
    devanagari_range = range(0x0900, 0x097F)
    devanagari_count = sum(1 for char in text if ord(char) in devanagari_range)
    
    # If more than 20% of characters are Devanagari, it's Hindi
    if devanagari_count > len(text) * 0.2:
        return "hi"
    
    return "en"


def parse_text(text: str) -> dict:
    """Structured listing fields from speech/text. `source` says which engine produced them."""
    result = fallback.parse_listing_text(text)
    result["source"] = "rules"
    if not text.strip():
        return result
    
    # Detect category from text
    detected_category, confidence = categorize_text(text)
    result["detected_category"] = detected_category
    result["category_confidence"] = confidence
    
    # Detect language
    language = _detect_language(text)
    result["language"] = language
    
    # Build category-aware prompt
    prompt = (
        "You extract a marketplace resource listing from a user's spoken or typed description "
        "(English, Hindi or Hinglish). Return JSON with keys: category (one of: "
        f"{CATEGORY_LIST}), name, description, location (neighbourhood only), city, capacity (string), "
        "price_amount (number in INR), price_unit (hour|day|week|month|trip), "
        'availability ({"days":[0-6 Monday=0], "start":"HH:MM", "end":"HH:MM"}), '
        'operating_hours (same shape, only if the owner says when they use it themselves), '
        "equipment (list), facilities (list), access_conditions, duration, contact_preferences. "
        "Use null for anything NOT explicitly stated. Never guess or invent values.\n\n"
        f"Guidance for {detected_category}: {get_category_guidance(detected_category)}\n\n"
        "User text:\n" + text[:3000]
    )
    
    try:
        llm = _clean_listing_fields(generate_json(prompt))
        for k, v in llm.items():
            if k == "description":
                continue
            result[k] = v
        result["source"] = "gemini+rules"
    except AIUnavailable:
        pass
    return result


def _resize(data: bytes, max_side: int = 768) -> tuple[bytes, str]:
    img = Image.open(io.BytesIO(data)).convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=80)
    return buf.getvalue(), "image/jpeg"


IMAGE_PROMPT = (
    "You analyse photos of a business resource offered for rent/sharing. Return JSON with keys: "
    "description (1-2 sentences of what is visibly shown), "
    f"category (one of: {CATEGORY_LIST}), detected_objects (list of strings), "
    "equipment (list), facilities (list), questions (list of things the owner must confirm, e.g. area, capacity), "
    'confidence ("low"|"medium"|"high"). Describe only what is visible. '
    "Do NOT infer exact measurements, capacity, or working condition."
)


def _clean_insight(data: dict, source: str) -> dict:
    def lst(key):
        v = data.get(key)
        return [str(i).strip() for i in v if str(i).strip()][:15] if isinstance(v, list) else []

    return {
        "source": source,
        "simulated": False,
        "description": str(data.get("description") or "")[:600],
        "category": data.get("category") if data.get("category") in CATEGORIES else None,
        "detected_objects": lst("detected_objects"),
        "equipment": lst("equipment"),
        "facilities": lst("facilities"),
        "questions": lst("questions"),
        "confidence": data.get("confidence") if data.get("confidence") in ("low", "medium", "high") else "low",
    }


def _unavailable_insight(kind: str) -> dict:
    return {
        "source": "unavailable",
        "simulated": True,
        "description": f"Automatic {kind} analysis is unavailable (no AI key or the AI call failed). "
        "The file is stored and will appear on the listing; please describe what it shows.",
        "category": None,
        "detected_objects": [],
        "equipment": [],
        "facilities": [],
        "questions": ["Please describe what this shows (equipment, space, condition)."],
        "confidence": "none",
    }


def analyze_image(data: bytes) -> dict:
    try:
        small, mime = _resize(data)
        return _clean_insight(generate_json(IMAGE_PROMPT, [(small, mime)]), "gemini")
    except AIUnavailable:
        return _unavailable_insight("image")
    except Exception:  # corrupt image etc.
        log.exception("image analysis failed")
        return _unavailable_insight("image")


def analyze_frames(frames: list[bytes]) -> dict:
    if not frames:
        return {**_unavailable_insight("video"), "description": "Video stored for playback. No frames were available for analysis."}
    prompt = IMAGE_PROMPT.replace("photos of", "representative frames from a short walkthrough video of")
    try:
        images = [_resize(f, 640) for f in frames[:4]]
        return _clean_insight(generate_json(prompt, images), "gemini")
    except AIUnavailable:
        return _unavailable_insight("video")
    except Exception:
        log.exception("frame analysis failed")
        return _unavailable_insight("video")


def build_listing_draft(
    transcript: str,
    text: str,
    image_insights: list[dict],
    video_insights: list[dict],
    existing: dict | None = None,
) -> dict:
    combined = "\n".join(p for p in (transcript, text) if p and p.strip())
    parsed = parse_text(combined) if combined else {"source": "none"}
    fields: dict = {k: v for k, v in parsed.items() if k not in ("source", "operating_hours", "detected_category", "category_confidence", "language")}
    sources = {k: "voice/text" for k in fields}

    # Fall back to values already saved on the draft if the user did not repeat them.
    for k, v in (existing or {}).items():
        if v not in (None, "", [], {}) and k not in fields:
            fields[k] = v
            sources[k] = "saved draft"
    # A partial answer such as "until 9 PM" must extend the saved window, not replace it.
    saved_av = (existing or {}).get("availability")
    if isinstance(saved_av, dict) and isinstance(fields.get("availability"), dict):
        fields["availability"] = {**saved_av, **fields["availability"]}

    media_insights = [i for i in image_insights + video_insights if i and not i.get("simulated")]
    cats = Counter(i["category"] for i in media_insights if i.get("category"))
    if not fields.get("category") and cats:
        fields["category"] = cats.most_common(1)[0][0]
        sources["category"] = "image/video (verify)"

    visual_equipment: list[str] = []
    for i in media_insights:
        for e in i.get("equipment", []) + i.get("detected_objects", []):
            if e.lower() not in (x.lower() for x in visual_equipment):
                visual_equipment.append(e)
    visual_facilities = sorted({f for i in media_insights for f in i.get("facilities", [])})
    if visual_equipment:
        fields["equipment"] = list(dict.fromkeys([*(fields.get("equipment") or []), *visual_equipment]))[:15]
        sources["equipment"] = "voice/text + image/video (verify)"
    if visual_facilities:
        fields["facilities"] = list(dict.fromkeys([*(fields.get("facilities") or []), *visual_facilities]))[:15]
        sources["facilities"] = "image/video (verify)"

    visual_summary = " ".join(i["description"] for i in media_insights if i.get("description")).strip()
    if not fields.get("description") and visual_summary:
        fields["description"] = visual_summary
        sources["description"] = "image/video (verify)"
    if not fields.get("name") and fields.get("category"):
        from ...domain import category_label

        label = category_label(fields["category"])
        fields["name"] = f"{label} in {fields['location']}" if fields.get("location") else label
        sources["name"] = "generated title"
    if fields.get("location") and not fields.get("city"):
        fields["city"] = "Bengaluru" if fields["location"] in AREAS else fields.get("city")

    missing = []
    for key in REQUIRED_FIELDS:
        v = fields.get(key)
        if key == "availability":
            if not (isinstance(v, dict) and v.get("start") and v.get("end")):
                missing.append(key)
        elif v in (None, ""):
            missing.append(key)

    questions = [REQUIRED_FIELDS[k] for k in missing]
    for i in media_insights:
        for q in i.get("questions", []):
            if q not in questions:
                questions.append(q)
    return {
        "fields": fields,
        "field_sources": sources,
        "missing_fields": missing,
        "follow_up_questions": questions[:8],
        "visual_summary": visual_summary or None,
        "operating_hours": parsed.get("operating_hours"),
        "engine": parsed.get("source"),
        "media_analysis_available": bool(media_insights),
        "language": parsed.get("language", "en"),
    }


def understand_requirement(text: str) -> dict:
    req = fallback.parse_requirement(text)
    req["source"] = "rules"
    language = _detect_language(text)
    req["language"] = language
    
    if not req["categories"] and text.strip():
        prompt = (
            f"A buyer described what they need. Choose the resource categories required from: {CATEGORY_LIST}. "
            'Return JSON {"categories": [..], "budget": number|null, "location": string|null}. '
            "Use only what the buyer said.\n\nBuyer:\n" + text[:1500]
        )
        try:
            data = generate_json(prompt)
            cats = [c for c in data.get("categories", []) if c in CATEGORIES and c != "other"]
            if cats:
                req["categories"] = cats[:5]
                req["source"] = "gemini+rules"
            if req["budget"] is None and isinstance(data.get("budget"), (int, float)):
                req["budget"] = float(data["budget"])
        except AIUnavailable:
            pass
    return req


def negotiation_message(role: str, action: str, amount: float, title: str, fallback_text: str) -> str:
    """Optional LLM phrasing. The amount and action are fixed by code, never by the model."""
    from ...config import settings

    if not (settings.ai_enabled and settings.negotiation_llm_messages):
        return fallback_text
    prompt = (
        f"Write ONE short, polite negotiation sentence (max 25 words) from the {role} agent for '{title}'. "
        f"Action: {action}. The only amount you may mention is Rs {amount:,.0f}. "
        'Return JSON {"message": "..."}.'
    )
    try:
        msg = str(generate_json(prompt).get("message", "")).strip()
        if msg and f"{amount:,.0f}" in msg.replace("₹", ""):
            return msg[:240]
    except AIUnavailable:
        pass
    return fallback_text


def _llm_enabled() -> bool:
    from ...config import settings

    return settings.ai_enabled


CHAT_INTENTS = (
    "create_listing", "search", "bundle", "negotiate", "enquire", "media_question",
    "idle_capacity", "demand", "enquiries", "pending_approvals", "help",
)


def classify_with_llm(text: str, context: str, history: list[dict] | None = None, language: str = "English") -> dict:
    """Fallback intent detection with conversation history. Returns {"intent": str|None, "reply": str|None}."""
    if not _llm_enabled():
        return {"intent": None, "reply": None}
    turns = "\n".join(f"User: {h['user']}\nAssistant: {h['assistant']}" for h in (history or [])[-6:])
    lang_note = "Hindi in Devanagari script" if language == "Hindi" else language
    prompt = (
        "You are Vox, the voice assistant of VOICE EXCHANGE, a marketplace for renting underused resources "
        "(kitchens, cold storage, vehicles, warehouses, equipment, studios, apartments, retail spaces, products) in Bengaluru. "
        f"Classify the user's message into one intent from: {', '.join(CHAT_INTENTS)}, or 'chitchat'. "
        "Meanings: create_listing=user offers/lists a resource or adds details to a draft; "
        "search=user wants to find a resource (including follow-ups like 'what about Indiranagar?' or 'cheaper ones'); "
        "bundle=user wants to start a business needing several resources; "
        "negotiate=user wants a lower price or proposes a new max/offer for a resource; "
        "enquire=user wants to contact or send an enquiry to a provider; "
        "media_question=user asks a follow-up about an uploaded photo/video/shelf; "
        "idle_capacity=user asks what unused capacity they have; demand=user asks about market demand; "
        "enquiries=user asks about their enquiries; pending_approvals=user asks what awaits approval; help=asks what you can do. "
        f'Return JSON {{"intent": "...", "reply": "..."}}. Put a friendly reply in {lang_note} (max 2 short sentences) in "reply" '
        "ONLY when the intent is chitchat or help — use Recent conversation to answer follow-up questions accurately, "
        "and never invent prices or listings.\n\n"
        f"State context: {context}\n\nRecent conversation:\n{turns or '(start of conversation)'}\n\nUser message:\n{text[:600]}"
    )
    try:
        data = generate_json(prompt)
    except AIUnavailable:
        return {"intent": None, "reply": None}
    intent = data.get("intent")
    reply = data.get("reply")
    return {
        "intent": intent if intent in CHAT_INTENTS else None,
        "reply": str(reply).strip()[:400] if isinstance(reply, str) and reply.strip() else None,
    }


def answer_about_media(question: str, blobs: list[bytes], language: str = "English") -> dict | None:
    """Answer a free-form question about photos/video frames, e.g. 'list the items on this shelf'."""
    if not blobs:
        return None
    ask = question.strip() or "List every item you can see."
    prompt = (
        "You are looking at photos, or frames from one short video, of a shop, shelf, kitchen, store room or similar place. "
        "Answer the user's request using ONLY what is visible. When asked to list or identify items, list every distinct product or item type "
        "you can recognise (merge duplicates, at most 40 entries) with an approximate quantity when it can be counted or estimated, "
        "for example 'about 12'. Name brands only if the label is legible. Never invent items; if something is unclear say so. "
        f"Write the spoken 'answer' in {language}: 1 to 3 short sentences, no lists inside it. Keep item names as they appear on the products. "
        'Return JSON {"answer": "...", "items": [{"name": "...", "quantity": "..." or null, "notes": "..." or null}], "uncertain": true|false}.\n\n'
        f"User request: {ask[:400]}"
    )
    try:
        data = generate_json(prompt, [_resize(b, 768) for b in blobs[:8]])
    except AIUnavailable:
        return None
    except Exception:
        log.exception("media question failed")
        return None
    items = []
    for it in data.get("items") or []:
        if isinstance(it, dict) and str(it.get("name") or "").strip():
            qty, notes = it.get("quantity"), it.get("notes")
            items.append({
                "name": str(it["name"]).strip()[:80],
                "quantity": str(qty).strip()[:30] if qty not in (None, "") else None,
                "notes": str(notes).strip()[:120] if notes not in (None, "") else None,
            })
    answer = str(data.get("answer") or "").strip()
    if not answer and not items:
        return None
    return {"answer": answer[:500] or "Here is what I can see.", "items": items[:40], "uncertain": bool(data.get("uncertain"))}


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def naturalize(draft: str, user_text: str, history: list[dict], language: str = "English") -> str:
    """Rewrite a factual draft as warm spoken conversation. Falls back to the draft if any number goes missing."""
    from ...config import settings

    if not (settings.ai_enabled and settings.naturalize_replies) or not draft.strip():
        return localize(draft, language) if language != "English" else draft
    turns = "\n".join(f"User: {h['user']}\nAssistant: {h['assistant']}" for h in history[-6:])
    prompt = (
        "You are Vox, the friendly voice assistant of VOICE EXCHANGE, a marketplace where people rent out or find "
        "underused kitchens, cold storage, vehicles, warehouses, equipment, studios, apartments, and retail spaces in Bengaluru. "
        "Rewrite the DRAFT reply so it sounds like a natural spoken conversation: warm, relaxed, at most 3 short sentences "
        "and under 60 words, contractions are fine, vary your phrasing, and briefly acknowledge what the user just said when it helps. "
        "HARD RULES: keep every number, price, time, name and fact exactly as in the draft; add no new facts, options or promises; "
        "if the draft asks a question or asks for confirmation, end with that same question; no markdown, no lists, no emojis. "
        f"Write in {'Hindi in Devanagari script, never romanised' if language == 'Hindi' else language}. Return JSON {{\"text\": \"...\"}}.\n\n"
        f"Recent conversation:\n{turns or '(start of conversation)'}\n\nUser just said: {user_text[:300] or '(sent attachments)'}\n\nDRAFT:\n{draft[:900]}"
    )
    try:
        out = generate_json(prompt, timeout=6).get("text")
    except AIUnavailable:
        out = None
    if isinstance(out, str) and out.strip() and _numbers(draft) <= _numbers(out) and len(out) <= len(draft) * 1.6 + 80:
        return out.strip()
    return localize(draft, language) if language != "English" else draft


def localize(reply: str, language: str) -> str:
    """Translate an already-factual reply (numbers kept intact). Returns the original on any failure."""
    if not _llm_enabled() or not reply:
        return reply
    prompt = (
        f"Translate this assistant message into {'Hindi in Devanagari script, never romanised' if language == 'Hindi' else language}. Keep every number, currency amount (₹) and proper name exactly as is. "
        'Return JSON {"text": "..."}.\n\n' + reply[:900]
    )
    try:
        out = generate_json(prompt).get("text")
    except AIUnavailable:
        return reply
    return out.strip() if isinstance(out, str) and out.strip() else reply



def _resize(data: bytes, max_side: int = 768) -> tuple[bytes, str]:
    img = Image.open(io.BytesIO(data)).convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=80)
    return buf.getvalue(), "image/jpeg"


IMAGE_PROMPT = (
    "You analyse photos of a business resource offered for rent/sharing. Return JSON with keys: "
    "description (1-2 sentences of what is visibly shown), "
    f"category (one of: {CATEGORY_LIST}), detected_objects (list of strings), "
    "equipment (list), facilities (list), questions (list of things the owner must confirm, e.g. area, capacity), "
    'confidence ("low"|"medium"|"high"). Describe only what is visible. '
    "Do NOT infer exact measurements, capacity, or working condition."
)


def _clean_insight(data: dict, source: str) -> dict:
    def lst(key):
        v = data.get(key)
        return [str(i).strip() for i in v if str(i).strip()][:15] if isinstance(v, list) else []

    return {
        "source": source,
        "simulated": False,
        "description": str(data.get("description") or "")[:600],
        "category": data.get("category") if data.get("category") in CATEGORIES else None,
        "detected_objects": lst("detected_objects"),
        "equipment": lst("equipment"),
        "facilities": lst("facilities"),
        "questions": lst("questions"),
        "confidence": data.get("confidence") if data.get("confidence") in ("low", "medium", "high") else "low",
    }


def _unavailable_insight(kind: str) -> dict:
    return {
        "source": "unavailable",
        "simulated": True,
        "description": f"Automatic {kind} analysis is unavailable (no AI key or the AI call failed). "
        "The file is stored and will appear on the listing; please describe what it shows.",
        "category": None,
        "detected_objects": [],
        "equipment": [],
        "facilities": [],
        "questions": ["Please describe what this shows (equipment, space, condition)."],
        "confidence": "none",
    }


def analyze_image(data: bytes) -> dict:
    try:
        small, mime = _resize(data)
        return _clean_insight(generate_json(IMAGE_PROMPT, [(small, mime)]), "gemini")
    except AIUnavailable:
        return _unavailable_insight("image")
    except Exception:  # corrupt image etc.
        log.exception("image analysis failed")
        return _unavailable_insight("image")


def analyze_frames(frames: list[bytes]) -> dict:
    if not frames:
        return {**_unavailable_insight("video"), "description": "Video stored for playback. No frames were available for analysis."}
    prompt = IMAGE_PROMPT.replace("photos of", "representative frames from a short walkthrough video of")
    try:
        images = [_resize(f, 640) for f in frames[:4]]
        return _clean_insight(generate_json(prompt, images), "gemini")
    except AIUnavailable:
        return _unavailable_insight("video")
    except Exception:
        log.exception("frame analysis failed")
        return _unavailable_insight("video")


def build_listing_draft(
    transcript: str,
    text: str,
    image_insights: list[dict],
    video_insights: list[dict],
    existing: dict | None = None,
) -> dict:
    combined = "\n".join(p for p in (transcript, text) if p and p.strip())
    parsed = parse_text(combined) if combined else {"source": "none"}
    fields: dict = {k: v for k, v in parsed.items() if k not in ("source", "operating_hours")}
    sources = {k: "voice/text" for k in fields}

    # Fall back to values already saved on the draft if the user did not repeat them.
    for k, v in (existing or {}).items():
        if v not in (None, "", [], {}) and k not in fields:
            fields[k] = v
            sources[k] = "saved draft"
    # A partial answer such as "until 9 PM" must extend the saved window, not replace it.
    saved_av = (existing or {}).get("availability")
    if isinstance(saved_av, dict) and isinstance(fields.get("availability"), dict):
        fields["availability"] = {**saved_av, **fields["availability"]}

    media_insights = [i for i in image_insights + video_insights if i and not i.get("simulated")]
    cats = Counter(i["category"] for i in media_insights if i.get("category"))
    if not fields.get("category") and cats:
        fields["category"] = cats.most_common(1)[0][0]
        sources["category"] = "image/video (verify)"

    visual_equipment: list[str] = []
    for i in media_insights:
        for e in i.get("equipment", []) + i.get("detected_objects", []):
            if e.lower() not in (x.lower() for x in visual_equipment):
                visual_equipment.append(e)
    visual_facilities = sorted({f for i in media_insights for f in i.get("facilities", [])})
    if visual_equipment:
        fields["equipment"] = list(dict.fromkeys([*(fields.get("equipment") or []), *visual_equipment]))[:15]
        sources["equipment"] = "voice/text + image/video (verify)"
    if visual_facilities:
        fields["facilities"] = list(dict.fromkeys([*(fields.get("facilities") or []), *visual_facilities]))[:15]
        sources["facilities"] = "image/video (verify)"

    visual_summary = " ".join(i["description"] for i in media_insights if i.get("description")).strip()
    if not fields.get("description") and visual_summary:
        fields["description"] = visual_summary
        sources["description"] = "image/video (verify)"
    if not fields.get("name") and fields.get("category"):
        from ...domain import category_label

        label = category_label(fields["category"])
        fields["name"] = f"{label} in {fields['location']}" if fields.get("location") else label
        sources["name"] = "generated title"
    if fields.get("location") and not fields.get("city"):
        fields["city"] = "Bengaluru" if fields["location"] in AREAS else fields.get("city")

    missing = []
    for key in REQUIRED_FIELDS:
        v = fields.get(key)
        if key == "availability":
            if not (isinstance(v, dict) and v.get("start") and v.get("end")):
                missing.append(key)
        elif v in (None, ""):
            missing.append(key)

    questions = [REQUIRED_FIELDS[k] for k in missing]
    for i in media_insights:
        for q in i.get("questions", []):
            if q not in questions:
                questions.append(q)
    return {
        "fields": fields,
        "field_sources": sources,
        "missing_fields": missing,
        "follow_up_questions": questions[:8],
        "visual_summary": visual_summary or None,
        "operating_hours": parsed.get("operating_hours"),
        "engine": parsed.get("source"),
        "media_analysis_available": bool(media_insights),
    }


def understand_requirement(text: str) -> dict:
    req = fallback.parse_requirement(text)
    req["source"] = "rules"
    if not req["categories"] and text.strip():
        prompt = (
            f"A buyer described what they need. Choose the resource categories required from: {CATEGORY_LIST}. "
            'Return JSON {"categories": [..], "budget": number|null, "location": string|null}. '
            "Use only what the buyer said.\n\nBuyer:\n" + text[:1500]
        )
        try:
            data = generate_json(prompt)
            cats = [c for c in data.get("categories", []) if c in CATEGORIES and c != "other"]
            if cats:
                req["categories"] = cats[:5]
                req["source"] = "gemini+rules"
            if req["budget"] is None and isinstance(data.get("budget"), (int, float)):
                req["budget"] = float(data["budget"])
        except AIUnavailable:
            pass
    return req


def negotiation_message(role: str, action: str, amount: float, title: str, fallback_text: str) -> str:
    """Optional LLM phrasing. The amount and action are fixed by code, never by the model."""
    from ...config import settings

    if not (settings.ai_enabled and settings.negotiation_llm_messages):
        return fallback_text
    prompt = (
        f"Write ONE short, polite negotiation sentence (max 25 words) from the {role} agent for '{title}'. "
        f"Action: {action}. The only amount you may mention is Rs {amount:,.0f}. "
        'Return JSON {"message": "..."}.'
    )
    try:
        msg = str(generate_json(prompt).get("message", "")).strip()
        if msg and f"{amount:,.0f}" in msg.replace("₹", ""):
            return msg[:240]
    except AIUnavailable:
        pass
    return fallback_text


def _llm_enabled() -> bool:
    from ...config import settings

    return settings.ai_enabled


CHAT_INTENTS = (
    "create_listing", "search", "bundle", "negotiate", "enquire", "media_question",
    "idle_capacity", "demand", "enquiries", "pending_approvals", "help",
)


def classify_with_llm(text: str, context: str, history: list[dict] | None = None, language: str = "English") -> dict:
    """Fallback intent detection with conversation history. Returns {"intent": str|None, "reply": str|None}."""
    if not _llm_enabled():
        return {"intent": None, "reply": None}
    turns = "\n".join(f"User: {h['user']}\nAssistant: {h['assistant']}" for h in (history or [])[-6:])
    lang_note = "Hindi in Devanagari script" if language == "Hindi" else language
    prompt = (
        "You are Vox, the voice assistant of VOICE EXCHANGE, a marketplace for renting underused resources "
        "(kitchens, cold storage, vehicles, warehouses, equipment, studios, machinery) in Bengaluru. "
        f"Classify the user's message into one intent from: {', '.join(CHAT_INTENTS)}, or 'chitchat'. "
        "Meanings: create_listing=user offers/lists a resource or adds details to a draft; "
        "search=user wants to find a resource (including follow-ups like 'what about Indiranagar?' or 'cheaper ones'); "
        "bundle=user wants to start a business needing several resources; "
        "negotiate=user wants a lower price or proposes a new max/offer for a resource; "
        "enquire=user wants to contact or send an enquiry to a provider; "
        "media_question=user asks a follow-up about an uploaded photo/video/shelf; "
        "idle_capacity=user asks what unused capacity they have; demand=user asks about market demand; "
        "enquiries=user asks about their enquiries; pending_approvals=user asks what awaits approval; help=asks what you can do. "
        f'Return JSON {{"intent": "...", "reply": "..."}}. Put a friendly reply in {lang_note} (max 2 short sentences) in "reply" '
        "ONLY when the intent is chitchat or help — use Recent conversation to answer follow-up questions accurately, "
        "and never invent prices or listings.\n\n"
        f"State context: {context}\n\nRecent conversation:\n{turns or '(start of conversation)'}\n\nUser message:\n{text[:600]}"
    )
    try:
        data = generate_json(prompt)
    except AIUnavailable:
        return {"intent": None, "reply": None}
    intent = data.get("intent")
    reply = data.get("reply")
    return {
        "intent": intent if intent in CHAT_INTENTS else None,
        "reply": str(reply).strip()[:400] if isinstance(reply, str) and reply.strip() else None,
    }


def answer_about_media(question: str, blobs: list[bytes], language: str = "English") -> dict | None:
    """Answer a free-form question about photos/video frames, e.g. 'list the items on this shelf'."""
    if not blobs:
        return None
    ask = question.strip() or "List every item you can see."
    prompt = (
        "You are looking at photos, or frames from one short video, of a shop, shelf, kitchen, store room or similar place. "
        "Answer the user's request using ONLY what is visible. When asked to list or identify items, list every distinct product or item type "
        "you can recognise (merge duplicates, at most 40 entries) with an approximate quantity when it can be counted or estimated, "
        "for example 'about 12'. Name brands only if the label is legible. Never invent items; if something is unclear say so. "
        f"Write the spoken 'answer' in {language}: 1 to 3 short sentences, no lists inside it. Keep item names as they appear on the products. "
        'Return JSON {"answer": "...", "items": [{"name": "...", "quantity": "..." or null, "notes": "..." or null}], "uncertain": true|false}.\n\n'
        f"User request: {ask[:400]}"
    )
    try:
        data = generate_json(prompt, [_resize(b, 768) for b in blobs[:8]])
    except AIUnavailable:
        return None
    except Exception:
        log.exception("media question failed")
        return None
    items = []
    for it in data.get("items") or []:
        if isinstance(it, dict) and str(it.get("name") or "").strip():
            qty, notes = it.get("quantity"), it.get("notes")
            items.append({
                "name": str(it["name"]).strip()[:80],
                "quantity": str(qty).strip()[:30] if qty not in (None, "") else None,
                "notes": str(notes).strip()[:120] if notes not in (None, "") else None,
            })
    answer = str(data.get("answer") or "").strip()
    if not answer and not items:
        return None
    return {"answer": answer[:500] or "Here is what I can see.", "items": items[:40], "uncertain": bool(data.get("uncertain"))}


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def naturalize(draft: str, user_text: str, history: list[dict], language: str = "English") -> str:
    """Rewrite a factual draft as warm spoken conversation. Falls back to the draft if any number goes missing."""
    from ...config import settings

    if not (settings.ai_enabled and settings.naturalize_replies) or not draft.strip():
        return localize(draft, language) if language != "English" else draft
    turns = "\n".join(f"User: {h['user']}\nAssistant: {h['assistant']}" for h in history[-6:])
    prompt = (
        "You are Vox, the friendly voice assistant of VOICE EXCHANGE, a marketplace where people rent out or find "
        "underused kitchens, cold storage, vehicles, warehouses, equipment and studios in Bengaluru. "
        "Rewrite the DRAFT reply so it sounds like a natural spoken conversation: warm, relaxed, at most 3 short sentences "
        "and under 60 words, contractions are fine, vary your phrasing, and briefly acknowledge what the user just said when it helps. "
        "HARD RULES: keep every number, price, time, name and fact exactly as in the draft; add no new facts, options or promises; "
        "if the draft asks a question or asks for confirmation, end with that same question; no markdown, no lists, no emojis. "
        f"Write in {'Hindi in Devanagari script, never romanised' if language == 'Hindi' else language}. Return JSON {{\"text\": \"...\"}}.\n\n"
        f"Recent conversation:\n{turns or '(start of conversation)'}\n\nUser just said: {user_text[:300] or '(sent attachments)'}\n\nDRAFT:\n{draft[:900]}"
    )
    try:
        out = generate_json(prompt, timeout=6).get("text")
    except AIUnavailable:
        out = None
    if isinstance(out, str) and out.strip() and _numbers(draft) <= _numbers(out) and len(out) <= len(draft) * 1.6 + 80:
        return out.strip()
    return localize(draft, language) if language != "English" else draft


def localize(reply: str, language: str) -> str:
    """Translate an already-factual reply (numbers kept intact). Returns the original on any failure."""
    if not _llm_enabled() or not reply:
        return reply
    prompt = (
        f"Translate this assistant message into {'Hindi in Devanagari script, never romanised' if language == 'Hindi' else language}. Keep every number, currency amount (₹) and proper name exactly as is. "
        'Return JSON {"text": "..."}.\n\n' + reply[:900]
    )
    try:
        out = generate_json(prompt).get("text")
    except AIUnavailable:
        return reply
    return out.strip() if isinstance(out, str) and out.strip() else reply
