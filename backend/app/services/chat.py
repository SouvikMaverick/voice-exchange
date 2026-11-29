"""Conversational orchestrator. Understanding is rules-first with an LLM fallback; every fact in a reply
comes from the database or deterministic engines, and every binding action waits for an explicit yes."""
import re
import uuid

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..domain import category_label, daily_rate
from ..models import ChatSession, Enquiry, Listing, ListingMedia, Negotiation, Resource, ResourceBundle, User
from ..routers.discovery import bundle_out
from ..routers.enquiries import enquiry_out
from ..routers.listings import AvailabilityIn, ListingFields, apply_fields, create_draft, load_listing, missing_for_publish
from ..routers.negotiation import neg_out
from ..serializers import availability_text, listing_out
from . import demand as demand_svc
from . import fusion, inventory as inventory_svc, media_store
from . import negotiation as engine
from .ai import fallback
from .ai import service as ai
from .drafting import analyse_media, existing_fields
from .matching import estimated_cost, match_listings, published_listings
from .media import MediaError, sniff, storage

DEFAULT_STATE = {
    "draft_listing_id": None,
    "pending": None,
    "last_listing_ids": [],
    "last_bundle_id": None,
    "last_negotiation_id": None,
    "last_requirement": None,
    "period_days": 10,
    "awaiting": None,
    "history": [],
}

AFFIRM = re.compile(
    r"^\W*(yes|yeah|yep|yup|sure|ok|okay|confirm|confirmed|go ahead|do it|please do|approve|approved|publish|send|looks good|that works|haan ji|ji haan|haan|ha|theek hai|thik hai|bilkul|kar do|kardo|bhej do|bhejo|हाँ जी|हाँ|हां|येस|ठीक है|कर दो|भेज दो|बिल्कुल|जी)(?=\W|$)",
    re.I,
)
CANCEL = re.compile(r"^\W*(no|nope|cancel|not now|stop|don'?t|never mind|nahi|nahin|mat|ruko|rehne do|नहीं|रुको|मत|रहने दो)(?=\W|$)", re.I)

# Romanised Hindi words that are rare in English; two of them mark a message as Hinglish.
HINGLISH = {
    "mujhe", "chahiye", "chahie", "hai", "hain", "kya", "nahi", "nahin", "haan", "aap", "mera", "meri", "mere", "mein", "kitna", "kitne",
    "kaise", "batao", "bataiye", "dikhao", "dikhaiye", "karo", "kijiye", "paas", "kiraye", "accha", "achha", "theek", "abhi", "yeh",
    "woh", "kahan", "kaun", "kab", "isme", "usme", "humein", "liye", "aur", "lekin", "bhej", "bhejo", "dena", "wala", "wali", "sasta",
}


def detect_language(text: str, previous: str = "en") -> str:
    """'hi' for Devanagari or romanised Hindi, 'en' for clear English, otherwise keep the previous language."""
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    tokens = re.findall(r"[a-z]+", text.lower())
    hits = sum(1 for t in tokens if t in HINGLISH)
    if hits >= 2 or (hits >= 1 and len(tokens) <= 3):
        return "hi"
    return "en" if len(tokens) >= 3 else previous


MEDIA_ASK = re.compile(
    r"\b(what|which|list|identify|count|how many|describe|tell me|name|read|inventory|items?|products?|brands?|see|visible|detect|show me)\b|क्या|कौन|कितने|बताओ|लिस्ट|सामान|\b(kya|kitne|batao|dikhao|saman|samaan)\b",
    re.I,
)
MEDIA_REF = re.compile(
    r"\b(in (the|this|that) (image|photo|picture|video|frame|shelf|shelves)|on (the|this|that) shelf|you (see|saw)|visible|how many|"
    r"(list|name|count|identify) (all |the |these |those |every )?(items|products|things|brands|bottles|boxes|packets))\b|इमेज|फोटो|वीडियो|शेल्फ|सामान की लिस्ट",
    re.I,
)
LISTING_STATEMENT = re.compile(
    r"\b(i have|i own|for rent|rent out|available|per (hour|day|week|month)|i can (rent|offer)|list my)\b|किराये|उपलब्ध|\b(kiraye|mere paas)\b|₹|\brs\.?\s*\d",
    re.I,
)

NEGOTIATE = re.compile(
    r"\b(negotiate|bargain|haggle|lower the price|better price|discount|cheaper|sasta|bhav|mol-?tol)\b|मोलभाव|मोल-तोल|सस्ता|बातचीत|बात कर|कम करो|कम करने|कीमत कम|दाम कम",
    re.I,
)
ENQUIRE = re.compile(r"\b(enquire|inquire|contact (them|the|this|that)|send (an? )?(enquiry|inquiry)|ask (them|the provider))\b|पूछताछ", re.I)

RULES: list[tuple[str, re.Pattern]] = [
    ("media_to_listing", re.compile(r"\b(turn|make|convert) (this|that|it|these|them) into (a )?listing\b|\blist (these|this|them)\b|इसे लिस्ट", re.I)),
    ("negotiate", NEGOTIATE),
    ("pending_approvals", re.compile(r"(pending|waiting|awaiting).{0,20}approv|needs? my approval|approve.{0,12}(deal|agreement)|\bagreements?\b", re.I)),
    ("idle_capacity", re.compile(r"\b(idle|unused|under-?utili[sz]ed|spare capacity|free hours|empty (hours|slots)|invisible inventory)\b|\bmoneti[sz]e\b|earn more", re.I)),
    ("demand", re.compile(r"\b(demand|trending|trends?|forecast|opportunit\w*|supply gap)\b", re.I)),
    ("enquiries", re.compile(r"\b(my enquir\w*|my inquir\w*|show (my )?(enquir|inquir)\w*|status of)\b", re.I)),
    ("enquire", ENQUIRE),
    ("help", re.compile(r"^\W*(hi|hello|hey|namaste|namaskar|नमस्ते)\W*$|\b(help|what can you do|how does this work|who are you)\b", re.I)),
    ("create_listing", re.compile(r"\b(i have|i own|i('m| am) offering|i want to (rent out|list|lease|share|sell)|i can (rent|offer)|for rent|for sale|for lease|to sell|sell my|selling my|rent out|list my|my (kitchen|warehouse|truck|van|studio|machine|space|cold))\b|मेरे पास|मेरी|किराये पर|\b(mere paas|kiraye (pe|par))\b", re.I)),
]
SEARCH_STRONG = re.compile(r"\b(find|looking for|show me|search|i need|start a|set ?up|open a|launch|establish|get me|chahiye|chahie|dhundo|dhoondo|dikhao|dikhaiye|shuru|start karna)\b|चाहिए|ढूंढ|खोज|दिखाओ|शुरू|खोलना|स्टार्ट|क्लाउड किचन", re.I)
SEARCH_WEAK = re.compile(r"\b(i want|rent|book)\b", re.I)

ORDINALS = [
    (re.compile(r"\b(first|1st|top|best)\b|पहला|पहली"), 0),
    (re.compile(r"\b(second|2nd)\b|दूसरा|दूसरी"), 1),
    (re.compile(r"\b(third|3rd)\b|तीसरा|तीसरी"), 2),
    (re.compile(r"\b(fourth|4th)\b"), 3),
    (re.compile(r"\blast\b"), -1),
]
GENERIC = {"commercial", "kitchen", "storage", "space", "shared", "with", "driver", "equipment", "delivery", "cooking", "set", "room", "walk", "unit"}
QUESTIONS = {
    "category": "what kind of resource it is (kitchen, warehouse, vehicle, equipment…)",
    "location": "which area of Bengaluru it is in",
    "price_amount": "what price you want, and per hour, day, week or month",
    "availability": "which hours it is free, for example 3 PM to 10 PM",
}


def inr(n: float | None) -> str:
    if n is None:
        return "—"
    s = str(int(round(n)))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = f"{head},{tail}"
    return f"₹{s}"


def price_text(r: Resource) -> str:
    return "price not set" if r.price_amount is None else f"{inr(r.price_amount)}/{r.price_unit}"


def has_devanagari(text: str) -> bool:
    return bool(re.search(r"[\u0900-\u097F]", text))


def is_affirm(text: str) -> bool:
    return bool(AFFIRM.match(text)) and len(text.split()) <= 6 and not re.search(r"\d", text)


def is_cancel(text: str) -> bool:
    return bool(CANCEL.match(text)) and len(text.split()) <= 6


def out(reply: str, blocks: list | None = None, suggestions: list | None = None, pending: dict | None = None, natural: bool = False) -> dict:
    return {"reply": reply, "blocks": blocks or [], "suggestions": suggestions or [], "pending": pending, "natural": natural}


def make_pending(state: dict, type_: str, payload: dict, summary: str, label: str = "Confirm") -> dict:
    p = {"id": uuid.uuid4().hex[:8], "type": type_, "payload": payload, "summary": summary, "confirm_label": label}
    state["pending"] = p
    return {"id": p["id"], "type": type_, "summary": summary, "confirm_label": label}


def _ordinal(t: str) -> int | None:
    for rx, idx in ORDINALS:
        if rx.search(t):
            return idx
    m = re.search(r"(?:number|#|option)\s*(\d)", t)
    return int(m.group(1)) - 1 if m else None


def parse_period(text: str) -> int | None:
    m = re.search(r"(\d+|a|one|two|three|four)\s*(day|week|month|दिन|हफ्ते|महीने)s?", text, re.I)
    if not m:
        return None
    words = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4}
    n = int(m.group(1)) if m.group(1).isdigit() else words[m.group(1).lower()]
    unit = m.group(2).lower()
    days = n * (7 if unit.startswith("week") or unit == "हफ्ते" else 30 if unit.startswith("month") or unit == "महीने" else 1)
    return max(1, min(days, 365))


def parse_amount(text: str, awaiting: bool = False) -> float | None:
    near = re.search(r"(?:max(?:imum)?|budget|up to|upto|at most|under|below|limit|afford|offer|pay)\D{0,14}?(?:₹|rs\.?)?\s*([\d,]{3,}(?:\.\d+)?)\s*(k|thousand|lakh)?", text, re.I)
    if near:
        v = float(near.group(1).replace(",", ""))
        suffix = (near.group(2) or "").lower()
        return v * (1000 if suffix in ("k", "thousand") else 100000 if suffix == "lakh" else 1)
    amounts = fallback.extract_amounts(text)
    if amounts:
        return amounts[0][0]
    if awaiting:
        m = re.search(r"([\d,]{3,}(?:\.\d+)?)\s*(k)?", text, re.I)
        if m:
            v = float(m.group(1).replace(",", ""))
            return v * 1000 if m.group(2) else v
    return None


def _amount_unit(text: str, listing: Listing) -> str:
    """The unit the buyer named next to their amount (per hour, per day…), falling back to the listing's own unit."""
    spans = fallback.extract_amounts(text)
    named = fallback.detect_unit(text, spans[0][2]) if spans else None
    return named or listing.resource.price_unit or "day"


# ---------- session ----------


def get_session(db: Session, user: User, session_id: str | None) -> ChatSession:
    sess = db.get(ChatSession, session_id) if session_id else None
    if not sess or sess.user_id != user.id:
        sess = ChatSession(id=uuid.uuid4().hex, user_id=user.id, state=dict(DEFAULT_STATE))
        db.add(sess)
        db.commit()
    return sess


def _remember(state: dict, listings: list[Listing]) -> None:
    state["last_listing_ids"] = [l.id for l in listings]


# ---------- resolving "the first one", "the Spice Route kitchen" ----------


def _resolve_listing(db: Session, text: str, state: dict) -> Listing | None:
    t = text.lower()
    cands = [l for l in (load_listing(db, i) for i in state.get("last_listing_ids") or []) if l]

    best, best_hits = None, 0
    for l in published_listings(db):
        tokens = [w for w in re.findall(r"[a-z]{4,}", l.resource.name.lower()) if w not in GENERIC]
        hits = sum(1 for w in tokens if w in t)
        if tokens and hits >= min(2, len(tokens)) and hits > best_hits:
            best, best_hits = l, hits
    if best:
        return best

    idx = _ordinal(t)
    if idx is not None and cands:
        try:
            return cands[idx]
        except IndexError:
            pass
    cats = fallback.detect_categories(text)
    for c in cands:
        if c.resource.category in cats:
            return c
    area = fallback.detect_area(text)
    for c in cands:
        if area and c.resource.location == area:
            return c
    return cands[0] if len(cands) == 1 else None


# ---------- classification ----------


def _asks_about_media(text: str) -> bool:
    """With a photo/video attached, a question or instruction about it is not a listing description."""
    return bool(text.strip()) and bool(MEDIA_ASK.search(text)) and not LISTING_STATEMENT.search(text)


def classify(db: Session, text: str, state: dict, has_media: bool) -> str | None:
    if has_media:
        return "media_question" if _asks_about_media(text) else "create_listing"
    for intent, rx in RULES:
        if rx.search(text):
            if intent == "create_listing" and re.search(r"\b(budget|i need|looking for|start a)\b", text, re.I):
                continue  # "I have a budget of…" is a buyer, not a provider
            return intent
    if state.get("last_media_ids") and MEDIA_REF.search(text):
        return "media_question"
    drafting = bool(state.get("draft_listing_id"))
    if SEARCH_STRONG.search(text):
        return "search"
    if drafting:
        return "answer"
    if SEARCH_WEAK.search(text):
        return "search"
    return None


# ---------- listing creation ----------


def _lone_time(text: str, start: str | None) -> str | None:
    m = re.fullmatch(
        r"\W*(?:until|till|up to|upto|to|by|ends? at|end time is|at|until about|around)?\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?\s*(?:o'clock|बजे)?\W*",
        text.strip(), re.I,
    )
    if not m:
        return None
    hour, minute, mer = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").lower()
    if hour > 23:
        return None
    if mer.startswith("p") and hour < 12:
        hour += 12
    elif mer.startswith("a") and hour == 12:
        hour = 0
    elif not mer and start and hour < 12 and int(start[:2]) >= 12:
        hour += 12
    return f"{hour:02d}:{minute:02d}"


def _short_answer_patch(text: str, listing: Listing, missing: list[str]) -> dict:
    patch: dict = {}
    av = listing.availability or {}
    if av.get("start") and not av.get("end"):
        end = _lone_time(text, av["start"])
        if end:
            patch["availability"] = {**av, "end": end}
    if "price_amount" in missing and re.fullmatch(r"\W*(?:₹|rs\.?)?\s*[\d,]{2,}\s*(?:rupees|rs)?\W*", text.strip(), re.I):
        patch["price_amount"] = float(re.sub(r"[^\d.]", "", text))
    floor = re.search(r"(?:lowest|minimum|at least|floor|min)\D{0,25}?(?:₹|rs\.?)?\s*([\d,]{3,})", text, re.I)
    if floor:
        patch["min_price"] = float(floor.group(1).replace(",", ""))
    return patch


def _fields_to_model(fields: dict) -> ListingFields:
    allowed = ("name", "category", "description", "location", "capacity", "price_amount", "price_unit", "equipment", "facilities", "access_conditions", "duration")
    data = {k: fields[k] for k in allowed if fields.get(k) not in (None, "", [])}
    av = fields.get("availability")
    if isinstance(av, dict) and av:
        data["availability"] = AvailabilityIn(**{k: v for k, v in av.items() if k in ("days", "start", "end")})
    return ListingFields(**data)


def _ensure_draft(db: Session, user: User, state: dict) -> Listing:
    listing = load_listing(db, state["draft_listing_id"]) if state.get("draft_listing_id") else None
    if not listing or listing.published or listing.resource.owner_id != user.id:
        listing = create_draft(db, user)
        db.commit()
        listing = load_listing(db, listing.id)
        state["draft_listing_id"] = listing.id
    return listing


def _missing_question(missing: list[str], listing: Listing) -> str:
    asks = []
    for key in missing:
        if key == "availability" and (listing.availability or {}).get("start"):
            asks.append("until what time it is available")
        elif key in QUESTIONS:
            asks.append(QUESTIONS[key])
    asks = asks[:2]
    return "Tell me " + " and ".join(asks) + "." if asks else ""


def _draft_reply(db: Session, user: User, state: dict, listing: Listing, intro: str = "", new_media: int = 0, errors: list[str] | None = None) -> dict:
    listing = load_listing(db, listing.id)
    missing = [m for m in missing_for_publish(listing) if m != "name"]
    r = listing.resource
    notes = [intro] if intro else []
    
    # Get language for language-aware responses
    lang = state.get("lang", "en")
    is_hindi = lang == "hi"

    insights = [m.analysis for m in listing.media if m.analysis]
    real = [i for i in insights if not i.get("simulated") and i.get("description")]
    if new_media:
        if real:
            notes.append("From your media I can see: " + real[-1]["description"].rstrip(".") + ". I'll treat that as a suggestion for you to verify.")
        else:
            notes.append("I saved your media, but I can't analyse it right now, so please tell me what it shows.")
    for e in errors or []:
        notes.append(e)

    block = {"type": "draft", "listing": listing_out(listing, user), "missing": missing, "ready": not missing, "insights": insights[-3:]}
    
    # Language-aware suggestions
    if is_hindi:
        photo_suggestion = "फोटो या वीडियो जोड़ें"
        cancel_suggestion = "इस लिस्टिंग को रद्द करें"
        more_suggestions = ["कीमत बदलें", "फोटो या वीडियो जोड़ें"]
        publish_suggestion = "प्रकाशित करें"
    else:
        photo_suggestion = "Add a photo or video"
        cancel_suggestion = "Cancel this listing"
        more_suggestions = ["Set my lowest price to ₹1,300", "Add a photo or video"]
        publish_suggestion = "Publish"
    
    if missing:
        notes.append(_missing_question(missing, listing))
        return out(" ".join(n for n in notes if n), [block], [photo_suggestion, cancel_suggestion])

    where = r.location or r.city
    place = "" if where in r.name else f" in {where}"
    notes.append(
        f"Your listing is ready: {r.name}{place}, {price_text(r)}, available {availability_text(listing.availability)}. "
        "Say 'publish' to put it live, or tell me what to change."
    )
    if not listing.media:
        notes.append(
            "फोटो या वीडियो जोड़ना वैकल्पिक है, पर इससे लोगों का भरोसा बढ़ता है। क्या आप एक जोड़ना चाहेंगे, या बिना फोटो के प्रकाशित करें?"
            if is_hindi
            else "A photo or video is optional but builds trust with buyers. Would you like to add one, or publish without it?"
        )
    pend = make_pending(state, "publish_listing", {"listing_id": listing.id}, f'Publish "{r.name}" to the marketplace?', publish_suggestion)
    return out(" ".join(n for n in notes if n), [block], more_suggestions, pend)


def h_create(db: Session, user: User, state: dict, text: str, saved: dict) -> dict:
    listing = _ensure_draft(db, user, state)

    images, videos = analyse_media(db, listing) if listing.media else ([], [])
    existing = existing_fields(listing)
    existing["description"] = listing.resource.description or None
    missing_now = [m for m in missing_for_publish(listing)]
    
    # Apply text patch if user provided description along with media
    # This allows: "upload photo + describe it" in one turn
    patch = _short_answer_patch(text, listing, missing_now) if text.strip() else None

    if patch:
        apply_fields(listing, ListingFields(**{k: (AvailabilityIn(**v) if k == "availability" else v) for k, v in patch.items()}))
        db.commit()
        listing = load_listing(db, listing.id)
        existing = existing_fields(listing)
        existing["description"] = listing.resource.description or None

    # If user provided both media and text, use text as primary, media as visual confirmation
    if text.strip() and saved.get("images") > 0:
        # Text + media: build listing from text with media insights
        draft = ai.build_listing_draft(text, "", images, videos, existing)
    elif text.strip():
        # Text only
        draft = ai.build_listing_draft(text, "", images, videos, existing)
    else:
        # Media only (no text description yet)
        draft = ai.build_listing_draft("", "", images, videos, existing)
    
    fields = dict(draft["fields"])
    if existing.get("description"):
        fields["description"] = existing["description"]
    apply_fields(listing, _fields_to_model(fields))
    if draft.get("visual_summary"):
        listing.visual_summary = draft["visual_summary"]
    db.commit()
    return _draft_reply(db, user, state, listing, new_media=saved["images"] + (1 if saved["video"] else 0), errors=saved["errors"])


def discard_draft(db: Session, user: User, state: dict) -> dict:
    listing = load_listing(db, state["draft_listing_id"]) if state.get("draft_listing_id") else None
    state["draft_listing_id"] = None
    state["pending"] = None
    if listing and not listing.published and listing.resource.owner_id == user.id:
        from .media import storage

        for m in listing.media:
            for key in [m.storage_key, m.thumbnail_key, *(m.frame_keys or [])]:
                storage.delete(key)
        resource = listing.resource
        db.delete(listing)
        db.flush()
        if not db.query(Listing).filter_by(resource_id=resource.id).count() and not resource.utilisation:
            db.delete(resource)
        db.commit()
    return out("I've discarded that draft. What would you like to do next?", suggestions=h_help(user)["suggestions"])


def execute_publish(db: Session, user: User, state: dict, payload: dict) -> dict:
    listing = load_listing(db, payload["listing_id"])
    if not listing or listing.resource.owner_id != user.id:
        return out("I couldn't find that listing any more.")
    missing = missing_for_publish(listing)
    if missing:
        return _draft_reply(db, user, state, listing, intro="It isn't complete yet.")
    listing.published = True
    listing.resource.status = "active"
    db.commit()
    listing = load_listing(db, listing.id)
    state["draft_listing_id"] = None
    _remember(state, [listing])
    return out(
        f"Done. “{listing.resource.name}” is now live for buyers to find.",
        [{"type": "listings", "items": [{"listing": listing_out(listing, user), "reasons": [], "score": None, "estimated_cost": None}]}],
        ["What capacity of mine is idle?", "What's in demand right now?"],
    )


# ---------- search & bundle ----------


def _requirement(text: str, state: dict) -> dict:
    req = ai.understand_requirement(text)
    req["raw"] = text
    period = parse_period(text)
    if period:
        state["period_days"] = period
    return req


def h_search(db: Session, user: User, state: dict, text: str) -> dict:
    req = _requirement(text, state)
    prior = state.get("last_requirement")
    # Carry over prior search/bundle filters when the user refines only area, budget, or duration.
    if prior and not req["categories"] and not req.get("intent") and (req.get("location") or req.get("budget") is not None or parse_period(text)):
        req = {
            **prior,
            "raw": text,
            "location": req.get("location") or prior.get("location"),
            "budget": req.get("budget") if req.get("budget") is not None else prior.get("budget"),
        }
    state["last_requirement"] = {k: req.get(k) for k in ("intent", "title", "budget", "location", "city", "categories", "keywords")}
    period = state["period_days"]
    if len(req["categories"]) > 1 or req.get("intent"):
        return h_bundle(db, user, state, req)
    if not req["categories"] and not req["keywords"]:
        return out("What are you looking for? For example: “a commercial kitchen in Koramangala under ₹20,000”.")

    matches = match_listings(db, req, limit=5, period_days=period)
    if not matches:
        return out("I couldn't find a published listing that matches. Try another area or a different resource type.", suggestions=["Find a commercial kitchen", "Find cold storage"])
    _remember(state, [m["listing"] for m in matches])
    state["offer"] = matches[0]["listing"].id
    top = matches[0]
    r = top["listing"].resource
    cost = estimated_cost(top["listing"], period)
    reply = f"I found {len(matches)} option{'s' if len(matches) != 1 else ''}. Best match: {r.name} in {r.location}, {price_text(r)}"
    reply += f" (about {inr(cost)} for {period} days)." if cost else "."
    if top["reasons"]:
        reply += f" {top['reasons'][0]}."
    reply += " Want me to negotiate the price or send an enquiry?"
    blocks = [{
        "type": "listings",
        "items": [{"listing": listing_out(m["listing"], user), "reasons": m["reasons"], "score": m["score"], "estimated_cost": estimated_cost(m["listing"], period)} for m in matches],
    }]
    return out(reply, blocks, ["Negotiate the first one", "Send an enquiry to the first one"])


def h_bundle(db: Session, user: User, state: dict, req: dict) -> dict:
    period = state["period_days"]
    try:
        bundle = fusion.generate_bundle(db, user, req, period)
    except fusion.FusionError as exc:
        return out(str(exc))
    data = bundle_out(db, bundle, user)
    state["last_bundle_id"] = bundle.id
    _remember(state, [load_listing(db, i.listing_id) for i in bundle.items])
    d = bundle.details
    reply = f"I put together “{bundle.title}” from {len(bundle.items)} real listings: about {inr(bundle.estimated_total)} for {period} days"
    if bundle.budget and d.get("budget_difference") is not None:
        diff = d["budget_difference"]
        reply += f", {inr(abs(diff))} {'under' if diff >= 0 else 'over'} your {inr(bundle.budget)} budget"
    reply += f". Feasibility {round(bundle.feasibility_score)}/100."
    if d.get("gaps"):
        reply += f" I couldn't find: {', '.join(d['gaps'])}."
    if not bundle.items:
        return out(reply, [{"type": "bundle", "bundle": data}])
    reply += " Shall I send enquiries to all of these providers?"
    pend = make_pending(state, "send_bundle_enquiries", {"bundle_id": bundle.id}, f"Send non-binding enquiries to {len(bundle.items)} providers?", "Send enquiries")
    return out(reply, [{"type": "bundle", "bundle": data}], ["Negotiate the kitchen, my max is ₹15,000", "Why this bundle?"], pend)


def execute_send_bundle(db: Session, user: User, state: dict, payload: dict) -> dict:
    bundle = db.get(ResourceBundle, payload["bundle_id"])
    if not bundle or bundle.buyer_id != user.id:
        return out("I couldn't find that bundle.")
    fusion.send_bundle_enquiries(db, bundle)
    return out(
        f"Enquiries sent to {len(bundle.items)} providers. They're non-binding; the bundle only counts as confirmed once every provider accepts. "
        "Want me to negotiate any of the prices?",
        [{"type": "bundle", "bundle": bundle_out(db, bundle, user)}],
        ["Negotiate the kitchen, my max is ₹15,000", "Show my enquiries"],
    )


# ---------- single enquiry ----------


def h_enquire(db: Session, user: User, state: dict, text: str, listing: Listing | None = None) -> dict:
    listing = listing or _resolve_listing(db, text, state)
    if not listing and state.get("last_negotiation_id"):
        prev_neg = db.get(Negotiation, state["last_negotiation_id"])
        if prev_neg:
            listing = load_listing(db, prev_neg.enquiry.listing_id)
    if not listing:
        state["awaiting"] = {"type": "pick", "for": "enquire"}
        return out("Which one? Say “the first one”, or its name.")
    if listing.resource.owner_id == user.id:
        return out("That's your own listing, so there's nobody to enquire with.")
    owner = listing.resource.owner.name
    pend = make_pending(state, "send_enquiry", {"listing_id": listing.id}, f"Send a non-binding enquiry to {owner} about “{listing.resource.name}”?", "Send enquiry")
    return out(f"Shall I send an enquiry to {owner} about {listing.resource.name}? It's non-binding.", [], [], pend)


def _get_or_create_enquiry(db: Session, user: User, listing: Listing, requirement: str = "") -> Enquiry:
    e = db.execute(
        select(Enquiry).where(Enquiry.buyer_id == user.id, Enquiry.listing_id == listing.id, Enquiry.status == "pending").order_by(Enquiry.id.desc())
    ).scalars().first()
    if not e:
        e = Enquiry(buyer_id=user.id, listing_id=listing.id, requirement=requirement)
        db.add(e)
        db.commit()
    return e


def _offer_summary(neg: Negotiation) -> str:
    buyer_offers = [o.amount for o in neg.offers if o.offered_by == "buyer" and o.status == "offered"]
    seller_counters = [o.amount for o in neg.offers if o.offered_by == "seller" and o.status == "countered"]
    parts = []
    if buyer_offers:
        parts.append(f"your agent opened at {inr(buyer_offers[0])}")
    if seller_counters:
        if len(seller_counters) > 1:
            parts.append(f"the seller countered down from {inr(neg.asking_price)} through {inr(seller_counters[0])} to {inr(seller_counters[-1])}")
        else:
            parts.append(f"the seller countered at {inr(seller_counters[0])}")
    return ", ".join(parts)


def execute_send_enquiry(db: Session, user: User, state: dict, payload: dict) -> dict:
    listing = load_listing(db, payload["listing_id"])
    if not listing or not listing.published:
        return out("That listing isn't available any more.")
    e = _get_or_create_enquiry(db, user, listing, "Enquiry sent via chat")
    return out(
        f"Enquiry sent to {listing.resource.owner.name} about {listing.resource.name}. It's non-binding; you'll see their reply in your enquiries.",
        [{"type": "enquiries", "items": [enquiry_out(e, user)]}],
        ["Show my enquiries", "Negotiate its price"],
    )


def h_negotiate(db: Session, user: User, state: dict, text: str, awaiting: dict | None = None) -> dict:
    listing = load_listing(db, awaiting["listing_id"]) if awaiting and awaiting.get("listing_id") else _resolve_listing(db, text, state)
    if not listing and state.get("last_negotiation_id"):
        prev_neg = db.get(Negotiation, state["last_negotiation_id"])
        if prev_neg:
            listing = load_listing(db, prev_neg.enquiry.listing_id)
    if not listing:
        state["awaiting"] = {"type": "pick", "for": "negotiate"}
        return out("Which listing should I negotiate? Say “the first one”, or its name, and your maximum price.")
    if listing.resource.owner_id == user.id:
        return out("That's your own listing. Switch to a buyer to negotiate it.")

    period = parse_period(text) or (awaiting or {}).get("period_days") or state["period_days"]
    amount = parse_amount(text, awaiting=bool(awaiting) or bool(state.get("last_negotiation_id")))
    if amount is None:
        state["awaiting"] = {"type": "max", "listing_id": listing.id, "period_days": period}
        return out(f"What's the most you'd pay for {listing.resource.name}? You can give it per {listing.resource.price_unit} or as a total for {period} days.")
    unit = _amount_unit(text, listing)
    maximum = daily_rate(amount, unit) * period  # the engine compares this against the period total
    state["awaiting"] = None
    state["period_days"] = period

    enquiry = _get_or_create_enquiry(db, user, listing, "Price negotiation via chat")
    try:
        neg = engine.start_negotiation(db, enquiry, maximum, period)
        engine.auto_run(db, neg)
    except engine.NegotiationError as exc:
        return out(exc.message)
    db.refresh(neg)
    state["last_negotiation_id"] = neg.id
    block = {"type": "negotiation", "negotiation": neg_out(neg, user)}
    name = listing.resource.name
    progression = _offer_summary(neg)
    if neg.status == "proposed_agreement":
        lead = f"{progression.capitalize()}, and they settled on {inr(neg.proposed_price)}" if progression else f"The agents settled on {inr(neg.proposed_price)}"
        reply = (
            f"{lead} for {period} days (original asking price was {inr(neg.asking_price)}, your maximum {inr(amount)} per {unit}, about {inr(maximum)} in total). "
            "This is only a proposal. Do you approve it?"
        )
        pend = make_pending(state, "approve_agreement", {"negotiation_id": neg.id}, f"Approve {inr(neg.proposed_price)} for {name}?", "Approve")
        return out(reply, [block], ["Show my enquiries"], pend)
    lead = f"{progression.capitalize()}, but they have not agreed yet" if progression else "The agents have not agreed yet"
    reply = (
        f"{lead}. Your maximum is {inr(amount)} per {unit} (about {inr(maximum)} for {period} days). "
        "Tell me a new maximum to try again, or say “send an enquiry” to contact the seller instead."
    )
    return out(reply, [block], ["Show my enquiries"])


def _party_role(neg: Negotiation, user: User) -> str | None:
    if neg.enquiry.buyer_id == user.id:
        return "buyer"
    if neg.enquiry.listing.resource.owner_id == user.id:
        return "seller"
    return None


def h_pending_approvals(db: Session, user: User, state: dict) -> dict:
    waiting = []
    for neg in db.execute(select(Negotiation).where(Negotiation.status == "proposed_agreement").order_by(Negotiation.id.desc())).scalars():
        role = _party_role(neg, user)
        if role and not (neg.approvals or {}).get(role):
            waiting.append((neg, role))
    if not waiting:
        return out("Nothing is waiting for your approval right now.", suggestions=["Show my enquiries"])
    neg, role = waiting[0]
    name = neg.enquiry.listing.resource.name
    other = neg.enquiry.buyer.name if role == "seller" else neg.enquiry.listing.resource.owner.name
    reply = f"{name}: the agents proposed {inr(neg.proposed_price)} with {other}. Do you approve?"
    if len(waiting) > 1:
        reply += f" ({len(waiting) - 1} more waiting after this.)"
    pend = make_pending(state, "approve_agreement", {"negotiation_id": neg.id}, f"Approve {inr(neg.proposed_price)} for {name}?", "Approve")
    return out(reply, [{"type": "negotiation", "negotiation": neg_out(neg, user)}], [], pend)


def execute_approve(db: Session, user: User, state: dict, payload: dict) -> dict:
    neg = db.get(Negotiation, payload["negotiation_id"])
    role = _party_role(neg, user) if neg else None
    if not neg or not role:
        return out("I couldn't find that agreement.")
    try:
        engine.approve(db, neg, role)
    except engine.NegotiationError as exc:
        return out(exc.message)
    db.refresh(neg)
    block = {"type": "negotiation", "negotiation": neg_out(neg, user)}
    if neg.status == "confirmed":
        return out(f"Both sides have approved. The booking is confirmed at {inr(neg.proposed_price)}.", [block])
    other = neg.enquiry.listing.resource.owner if role == "buyer" else neg.enquiry.buyer
    return out(
        f"Your approval is recorded. It only becomes a booking once {other.name} approves too.",
        [block, {"type": "switch_user", "user_id": other.id, "name": other.name, "label": f"Continue as {other.name} to approve"}],
    )


# ---------- insights ----------


def h_inventory(db: Session, user: User, state: dict) -> dict:
    ov = inventory_svc.overview(db, user.id)
    if not ov["items"]:
        return out("I don't see any idle capacity for you yet. Try this as a provider with a schedule, such as Priya Nair.")
    top = ov["items"][0]
    reply = (
        f"You have about {ov['total_idle_hours_per_week']} idle hours a week across {ov['resources_with_idle_capacity']} resource(s), "
        f"worth roughly {inr(ov['potential_monthly_revenue'])} a month at the demo's assumed occupancy. {top['suggestion']['headline']}"
    )
    pend = make_pending(state, "create_idle_draft", {"resource_id": top["resource_id"]}, f"Create a draft listing for {top['name']}?", "Create draft")
    return out(reply, [{"type": "inventory", "overview": ov}], [], pend)


def execute_idle_draft(db: Session, user: User, state: dict, payload: dict) -> dict:
    res = db.get(Resource, payload["resource_id"])
    if not res or res.owner_id != user.id:
        return out("I couldn't find that resource.")
    analysis = inventory_svc.analyse_resource(db, res)
    if not analysis:
        return out("That resource has no idle capacity any more.")
    listing = inventory_svc.create_draft_listing(db, res, analysis["suggestion"]["availability"])
    state["draft_listing_id"] = listing.id
    return _draft_reply(db, user, state, listing, intro="I've drafted it. Nothing is published yet.")


def h_demand(db: Session, user: User, state: dict, text: str) -> dict:
    cats = fallback.detect_categories(text)
    cat = cats[0] if cats else "commercial_kitchen"
    d = demand_svc.overview(db, cat)
    if d.get("empty"):
        return out("There's no demand data yet.")
    entry = next((c for c in d["categories"] if c["category"] == cat), None)
    opp = next((o for o in d["opportunities"] if o["label"] == category_label(cat)), d["opportunities"][0] if d["opportunities"] else None)
    reply = f"{d['selected_label']}: "
    if entry:
        growth = entry["growth_pct"]
        reply += f"{entry['demand_30d']} requests in the last 30 days" + (f", {growth:+.0f}% versus the 30 days before" if growth is not None else "") + ". "
    if opp:
        reply += f"Biggest gap: {opp['location']}, {opp['demand_30d']} requests against {opp['live_listings']} live listing(s). "
    reply += "This is synthetic demonstration data, not a verified forecast."
    return out(reply, [{"type": "demand", "demand": d}], ["What's in demand for cold storage?", "What capacity of mine is idle?"])


def h_enquiries(db: Session, user: User, state: dict) -> dict:
    stmt = (
        select(Enquiry)
        .join(Listing, Listing.id == Enquiry.listing_id)
        .join(Resource, Resource.id == Listing.resource_id)
        .where((Enquiry.buyer_id == user.id) | (Resource.owner_id == user.id))
        .order_by(Enquiry.id.desc())
        .limit(8)
    )
    rows = [enquiry_out(e, user) for e in db.execute(stmt).scalars()]
    if not rows:
        return out("You have no enquiries yet.")
    pending = sum(1 for r in rows if r["status"] == "pending")
    return out(f"You have {len(rows)} recent enquir{'ies' if len(rows) != 1 else 'y'}, {pending} still pending.", [{"type": "enquiries", "items": rows}], ["Anything waiting for my approval?"])


def h_help(user: User) -> dict:
    if user.user_type in ("provider", "both"):
        chips = ["I have a commercial kitchen in Koramangala available after 3 PM for ₹1,500 per day", "What capacity of mine is sitting idle?", "Anything waiting for my approval?", "Which resources are in demand?"]
    else:
        chips = ["I want to start a cloud kitchen in Bengaluru with a budget of ₹40,000", "Find cold storage near HSR Layout", "Where is demand growing?", "Show my enquiries"]
    return out(
        f"Hi {user.name.split()[0]}. Tell me what you have or what you need, in English or Hindi, and add photos or a short video if you like. I'll do the rest and always ask before anything goes live.",
        suggestions=chips,
    )


# ---------- looking at photos and video ----------


def h_media_question(db: Session, user: User, state: dict, text: str) -> dict:
    media = [m for m in (db.get(ListingMedia, i) for i in state.get("last_media_ids") or []) if m and m.owner_id == user.id]
    if not media:
        return out("Send me a photo or a short video first, then ask what you'd like to know about it.")
    if not ai._llm_enabled():
        return out("I can only look inside photos and videos when the Gemini connection is on, and it's off right now. I've kept your media, though.")
    
    # Get language for language-aware responses
    lang = state.get("lang", "en")
    is_hindi = lang == "hi"
    
    blobs: list[bytes] = []
    for m in media:
        keys = [m.storage_key] if m.media_type == "image" else list(m.frame_keys or [])[:6]
        for k in keys:
            try:
                blobs.append(storage.read(k))
            except OSError:
                continue
    result = ai.answer_about_media(text, blobs, "Hindi" if is_hindi else "English")
    if result is None:
        error_msg = "मुझे इसका स्पष्ट विश्लेषण नहीं हो सका। क्या आप फिर से पूछ सकते हैं या तीव्र फोटो भेज सकते हैं?" if is_hindi else "I couldn't get a clear read on that. Could you ask again, or send a sharper photo or a few more angles?"
        return out(error_msg)
    state["last_items"] = [i["name"] for i in result["items"]]
    
    # Language-aware suggestions
    if is_hindi:
        suggestions = ["कितने हैं?", "इसे लिस्टिंग में बदलें"] if result["items"] else ["कृपया विस्तार से बताएं"]
    else:
        suggestions = ["How many of each are there?", "Turn this into a listing"] if result["items"] else ["Try describing what to look for"]
    
    reply = result["answer"]
    if result["uncertain"]:
        uncertain_msg = " कुछ चीजें स्पष्ट नहीं थीं, कृपया सूची की जांच करें।" if is_hindi else " Some of it wasn't clear, so please double-check the list."
        reply += uncertain_msg
    return out(reply, [{"type": "items", "items": result["items"], "uncertain": result["uncertain"]}] if result["items"] else [], suggestions, natural=True)


def h_media_to_listing(db: Session, user: User, state: dict) -> dict:
    listing = load_listing(db, state["draft_listing_id"]) if state.get("draft_listing_id") else None
    if not listing or listing.resource.owner_id != user.id or listing.published:
        lang = state.get("lang", "en")
        error_msg = "कृपया पहले फोटो या वीडियो भेजें, और मैं उससे एक लिस्टिंग बनाऊंगा।" if lang == "hi" else "Send me the photos or video first, and I'll build a listing from them."
        return out(error_msg)
    items = state.get("last_items") or []
    if items:
        apply_fields(listing, ListingFields(equipment=items[:15]))
        if not listing.resource.description:
            listing.resource.description = "Items visible in the media: " + ", ".join(items[:15]) + "."
        db.commit()
    return _draft_reply(db, user, state, listing, intro="I've started a draft from your media.")


# ---------- confirmation ----------


EXECUTORS = {
    "publish_listing": execute_publish,
    "send_bundle_enquiries": execute_send_bundle,
    "send_enquiry": execute_send_enquiry,
    "approve_agreement": execute_approve,
    "create_idle_draft": execute_idle_draft,
}


def resolve_pending(db: Session, user: User, state: dict, decision: str) -> dict:
    pending = state.get("pending")
    if not pending:
        return out("There's nothing waiting for confirmation.")
    state["pending"] = None
    if decision != "confirm":
        return out("Okay, I won't do that. What would you like instead?")
    return EXECUTORS[pending["type"]](db, user, state, pending["payload"])


def _looks_like_listing_details(db: Session, text: str, state: dict) -> bool:
    """True when rules (or the AI being off) mean we should treat the message as a draft answer."""
    if not ai._llm_enabled():
        return True
    listing = load_listing(db, state["draft_listing_id"]) if state.get("draft_listing_id") else None
    if listing and _short_answer_patch(text, listing, missing_for_publish(listing)):
        return True
    return bool(set(fallback.parse_listing_text(text)) - {"name", "description"})


# ---------- entry point ----------


def _save_attachments(db: Session, user: User, state: dict, files: list[UploadFile], frames: list[UploadFile], duration: float | None) -> tuple[dict, bool]:
    saved = {"images": 0, "video": False, "errors": [], "media_ids": []}
    if not files:
        return saved, False
    listing = _ensure_draft(db, user, state)
    images, video = [], None
    for f in files[:10]:
        head = f.file.read(16)
        f.file.seek(0)
        try:
            kind, _ = sniff(head.ljust(16, b"\0"))
        except MediaError as exc:
            saved["errors"].append(f"{f.filename}: {exc.message}")
            continue
        if kind == "image":
            images.append(f)
        elif video is None:
            video = f
    if images:
        uploaded, errors = media_store.save_images(db, listing, user, images)
        saved["images"] = len(uploaded)
        saved["media_ids"] += [m.id for m in uploaded]
        saved["errors"] += [f"{e['filename']}: {e['message']}" for e in errors]
    if video:
        try:
            vm = media_store.save_video(db, listing, user, video, frames, duration)
            saved["video"] = True
            saved["media_ids"].append(vm.id)
        except MediaError as exc:
            saved["errors"].append(f"{video.filename}: {exc.message}")
    return saved, bool(saved["images"] or saved["video"])


def _state_summary(state: dict) -> str:
    parts = []
    if state.get("draft_listing_id"):
        parts.append("a listing draft is in progress")
    if state.get("last_listing_ids"):
        parts.append(f"{len(state['last_listing_ids'])} listing(s) were just shown")
    if state.get("last_bundle_id"):
        parts.append("a resource bundle was just assembled")
    if state.get("last_negotiation_id"):
        parts.append("a price negotiation is in progress")
    if state.get("last_items"):
        parts.append(f"items were just identified from uploaded media: {', '.join(state['last_items'][:8])}")
    return "; ".join(parts) or "no active task"


FALLBACK_REPLY = {
    "hi": "माफ़ कीजिए, मैं यह जवाब अभी हिंदी में नहीं दे पा रहा हूँ। कृपया एक बार फिर कोशिश करें।",
    "en": "Sorry, I couldn't put that reply together just now. Please try again.",
}
LANG_NAME = {"hi": "Hindi", "en": "English"}


def _script_ok(text: str, lang: str) -> bool:
    """True when the text is written in the session language. Names, numbers and symbols are ignored."""
    devanagari = len(re.findall(r"[\u0900-\u097F]", text))
    letters = len(re.findall(r"[A-Za-z\u0900-\u097F]", text))
    if not letters:
        return True
    if lang == "hi":
        return devanagari / letters >= 0.2
    return devanagari / letters <= 0.05


def _session_language(text: str, state: dict, requested: str | None) -> str:
    """The user's EN / हि preference wins. Without one, fall back to detecting the message language."""
    if requested in ("en", "hi"):
        return requested
    return detect_language(text, state.get("lang", "en"))


def _in_language(reply: str, lang: str) -> str:
    """Every reply must be in the session language: translate if needed, else use a fixed fallback."""
    if not reply or _script_ok(reply, lang):
        return reply
    translated = ai.localize(reply, LANG_NAME[lang])
    return translated if _script_ok(translated, lang) else FALLBACK_REPLY[lang]


def _in_language_chips(chips: list[str], lang: str) -> list[str]:
    if not chips or all(_script_ok(c, lang) for c in chips):
        return chips
    translated = [line.strip(" -•") for line in ai.localize("\n".join(chips), LANG_NAME[lang]).splitlines() if line.strip()]
    return translated if len(translated) == len(chips) else []


def finalize_reply(result: dict, text: str, state: dict, lang: str) -> dict:
    """Make the outgoing reply sound natural and stay strictly in the session language."""
    history = state.get("history") or []
    if result["reply"]:
        if not result.get("natural"):
            result["reply"] = ai.naturalize(result["reply"], text, history, LANG_NAME[lang])
        result["reply"] = _in_language(result["reply"], lang)
        if result.get("suggestions"):
            result["suggestions"] = _in_language_chips(result["suggestions"], lang)
        state["history"] = [*history, {"user": text[:200], "assistant": result["reply"][:300]}][-4:]
    result["lang"] = "hi-IN" if lang == "hi" else "en-IN"
    return result


def handle_message(
    db: Session, user: User, sess: ChatSession, text: str, files: list[UploadFile], frames: list[UploadFile], duration: float | None,
    language: str | None = None,
) -> dict:
    state = {**DEFAULT_STATE, **(sess.state or {})}
    saved, has_media = _save_attachments(db, user, state, files, frames, duration)
    has_media = has_media and (saved["images"] > 0 or saved["video"])
    if saved["media_ids"]:
        state["last_media_ids"] = saved["media_ids"]
    lang = _session_language(text, state, language)
    state["lang"] = lang

    result = finalize_reply(_route(db, user, state, text, saved, has_media, bool(files)), text, state, lang)
    sess.state = dict(state)
    db.commit()
    result["session_id"] = sess.id
    return result


def _route(db: Session, user: User, state: dict, text: str, saved: dict, has_media: bool, attempted_files: bool) -> dict:
    intent = None
    offer = state.pop("offer", None)  # an offer only answers the message sent right after it

    # A typed yes/no settles a waiting confirmation (the buttons do the same via /confirm)
    if state.get("pending") and text and not has_media:
        if is_affirm(text):
            return resolve_pending(db, user, state, "confirm")
        if is_cancel(text):
            return resolve_pending(db, user, state, "cancel")
    
    # Check if user is responding to an ongoing negotiation with a price
    if not attempted_files and state.get("last_negotiation_id") and parse_amount(text, awaiting=True) is not None:
        intent = "negotiate"
    
    history = state.get("history") or []
    lang_name = "Hindi" if state.get("lang") == "hi" else "English"
    ctx = _state_summary(state)
    
    # Handle awaiting states (picking a listing or specifying a max price)
    awaiting = state.get("awaiting")
    if awaiting and text and not has_media:
        if is_cancel(text):
            state["awaiting"] = None
            return out("No problem. What next?")
        if awaiting["type"] == "max" and parse_amount(text, awaiting=True) is not None:
            return h_negotiate(db, user, state, text, awaiting)
        if awaiting["type"] == "pick":
            target = _resolve_listing(db, text, state)
            if target:
                state["awaiting"] = None
                _remember(state, [target])
                handler = h_negotiate if awaiting["for"] == "negotiate" else h_enquire
                return handler(db, user, state, text)
        state["awaiting"] = None

    # The reply to a search offered negotiating or enquiring about the top result; "हाँ", "₹500 दे सकता हूँ" etc. answer it
    if offer and text and not has_media and (AFFIRM.match(text) or NEGOTIATE.search(text) or ENQUIRE.search(text)):
        listing = _resolve_listing(db, text, state) or load_listing(db, offer)
        if listing and ENQUIRE.search(text) and not NEGOTIATE.search(text):
            return h_enquire(db, user, state, text, listing)
        if listing:
            return h_negotiate(db, user, state, text, {"type": "max", "listing_id": listing.id, "period_days": state["period_days"]})

    prev_pending = state.get("pending")
    if state.get("pending") and (text or has_media):
        state["pending"] = None  # a new request supersedes the unanswered confirmation

    # Only classify if intent hasn't been determined yet
    if intent is None:
        intent = classify(db, text, state, True) if has_media else classify(db, text, state, False)
    
    # Refine the classification with LLM if needed
    if intent == "answer" and not _looks_like_listing_details(db, text, state):
        guess = ai.classify_with_llm(text, ctx + "; if the message gives details about the resource being listed, classify it as create_listing", history, lang_name)
        if guess["intent"] is None and guess["reply"]:
            state["pending"] = prev_pending  # small talk must not cancel a waiting confirmation
            pend = {k: prev_pending[k] for k in ("id", "type", "summary", "confirm_label")} if prev_pending else None
            return out(guess["reply"], suggestions=[], pending=pend, natural=True)
        if guess["intent"] not in (None, "create_listing"):
            intent = guess["intent"]
    
    if intent is None:
        guess = ai.classify_with_llm(text, ctx, history, lang_name)
        intent = guess["intent"]
        if intent is None and guess["reply"]:
            state["pending"] = prev_pending
            pend = {k: prev_pending[k] for k in ("id", "type", "summary", "confirm_label")} if prev_pending else None
            return out(guess["reply"], suggestions=h_help(user)["suggestions"], pending=pend)
    
    if intent == "help" or intent is None:
        return h_help(user)

    if intent in ("create_listing", "answer"):
        return h_create(db, user, state, text, saved)
    if intent == "media_question":
        return h_media_question(db, user, state, text)
    if intent == "media_to_listing":
        return h_media_to_listing(db, user, state)
    if intent == "search" or intent == "bundle":
        return h_search(db, user, state, text)
    if intent == "negotiate":
        return h_negotiate(db, user, state, text)
    if intent == "enquire":
        return h_enquire(db, user, state, text)
    if intent == "pending_approvals":
        return h_pending_approvals(db, user, state)
    if intent == "idle_capacity":
        return h_inventory(db, user, state)
    if intent == "demand":
        return h_demand(db, user, state, text)
    if intent == "enquiries":
        return h_enquiries(db, user, state)
    return h_help(user)
