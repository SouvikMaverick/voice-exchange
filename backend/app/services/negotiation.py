"""Deterministic negotiation engine. The LLM may only phrase messages; amounts and decisions come from here."""
from sqlalchemy.orm import Session

from ..models import Booking, Enquiry, Negotiation, Offer
from .ai import service as ai
from .fusion import refresh_bundle_status

MAX_ROUNDS = 4
ACCEPT_TOLERANCE = 1.08


class NegotiationError(Exception):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.message = message
        self.status = status


def _rnd(x: float) -> float:
    return round(x / 50) * 50


def buyer_offer(k: int, n: int, asking: float, buyer_max: float) -> float:
    start = min(buyer_max, asking * 0.7)
    amount = start + (buyer_max - start) * (k / max(1, n - 1))
    return min(buyer_max, _rnd(amount))


def seller_plan(k: int, n: int, asking: float, seller_min: float) -> float:
    return max(seller_min, _rnd(asking - (asking - seller_min) * (k + 1) / n))


def seller_decision(offer: float, k: int, n: int, asking: float, seller_min: float) -> tuple[str, float]:
    plan = seller_plan(k, n, asking, seller_min)
    if offer >= seller_min and (offer >= plan or k == n - 1):
        return "accept", offer
    return "counter", plan


def buyer_decision(counter: float, offer: float, buyer_max: float, k: int, n: int) -> bool:
    return counter <= buyer_max and (counter <= offer * ACCEPT_TOLERANCE or k == n - 1)


def start_negotiation(db: Session, enquiry: Enquiry, buyer_maximum: float, period_days: int) -> Negotiation:
    resource = enquiry.listing.resource
    if not resource.price_amount:
        raise NegotiationError("This listing has no price to negotiate")
    from ..domain import daily_rate

    asking = (daily_rate(resource.price_amount, resource.price_unit) or 0) * period_days
    if enquiry.bundle_id and enquiry.proposed_price:
        asking = enquiry.proposed_price
    factor = asking / resource.price_amount if resource.price_amount else 1
    if resource.min_price is not None:
        floor = resource.min_price * factor
    else:
        floor = _rnd(asking * 0.85)
    neg = Negotiation(
        enquiry_id=enquiry.id,
        buyer_maximum=buyer_maximum,
        seller_minimum=min(floor, asking),
        asking_price=asking,
        status="open",
        max_rounds=MAX_ROUNDS,
        period_days=period_days,
        approvals={"buyer": False, "seller": False},
    )
    db.add(neg)
    db.commit()
    db.refresh(neg)
    return neg


def _title(neg: Negotiation) -> str:
    return neg.enquiry.listing.resource.name


def _add(db: Session, neg: Negotiation, who: str, amount: float, status: str, action: str, text: str) -> Offer:
    msg = ai.negotiation_message(who, action, amount, _title(neg), text)
    offer = Offer(negotiation_id=neg.id, offered_by=who, amount=amount, message=msg, status=status)
    neg.offers.append(offer)
    db.add(offer)
    return offer


def _propose(neg: Negotiation, price: float) -> None:
    neg.status = "proposed_agreement"
    neg.proposed_price = price


def _seller_turn(db: Session, neg: Negotiation, offer: float, k: int) -> None:
    action, amount = seller_decision(offer, k, neg.max_rounds, neg.asking_price, neg.seller_minimum)
    if action == "accept":
        _add(db, neg, "seller", amount, "accepted", "accept the offer", f"Seller agent accepts ₹{amount:,.0f}.")
        _propose(neg, amount)
    else:
        _add(db, neg, "seller", amount, "countered", "counter", f"Seller agent counters at ₹{amount:,.0f}.")


def submit_buyer_offer(db: Session, neg: Negotiation, amount: float, automated: bool = False) -> Negotiation:
    if neg.status != "open":
        raise NegotiationError(f"Negotiation is {neg.status.replace('_', ' ')}", 409)
    if neg.round_count >= neg.max_rounds:
        raise NegotiationError("Maximum negotiation rounds reached", 409)
    if amount <= 0:
        raise NegotiationError("Offer must be positive")
    if amount > neg.buyer_maximum:
        raise NegotiationError("Offer exceeds the buyer's maximum budget")
    k = neg.round_count
    neg.round_count += 1
    label = "Buyer agent" if automated else "Buyer"
    _add(db, neg, "buyer", amount, "offered", "offer", f"{label} offers ₹{amount:,.0f}.")
    _seller_turn(db, neg, amount, k)
    if neg.status == "open" and neg.round_count >= neg.max_rounds:
        neg.status = "no_deal"
    db.commit()
    db.refresh(neg)
    return neg


def accept_counter(db: Session, neg: Negotiation) -> Negotiation:
    last = neg.offers[-1] if neg.offers else None
    if neg.status != "open" or not last or last.offered_by != "seller" or last.status != "countered":
        raise NegotiationError("There is no seller counteroffer to accept", 409)
    if last.amount > neg.buyer_maximum:
        raise NegotiationError("Counteroffer exceeds the buyer's maximum budget")
    _add(db, neg, "buyer", last.amount, "accepted", "accept the counteroffer", f"Buyer accepts ₹{last.amount:,.0f}.")
    _propose(neg, last.amount)
    db.commit()
    db.refresh(neg)
    return neg


def auto_run(db: Session, neg: Negotiation) -> Negotiation:
    """Let the buyer and seller agents play out the remaining rounds."""
    while neg.status == "open" and neg.round_count < neg.max_rounds:
        k = neg.round_count
        amount = buyer_offer(k, neg.max_rounds, neg.asking_price, neg.buyer_maximum)
        submit_buyer_offer(db, neg, amount, automated=True)
        if neg.status != "open":
            break
        counter = neg.offers[-1]
        if buyer_decision(counter.amount, amount, neg.buyer_maximum, k, neg.max_rounds):
            accept_counter(db, neg)
    return neg


def reject(db: Session, neg: Negotiation) -> Negotiation:
    if neg.status not in ("open", "proposed_agreement"):
        raise NegotiationError(f"Negotiation is {neg.status.replace('_', ' ')}", 409)
    neg.status = "rejected"
    db.commit()
    db.refresh(neg)
    return neg


def approve(db: Session, neg: Negotiation, role: str) -> Negotiation:
    """Human approval. Only when both sides approve does a booking exist."""
    if neg.status != "proposed_agreement":
        raise NegotiationError("There is no proposed agreement to approve", 409)
    approvals = dict(neg.approvals or {})
    approvals[role] = True
    neg.approvals = approvals
    if approvals.get("buyer") and approvals.get("seller"):
        neg.status = "confirmed"
        enquiry = neg.enquiry
        if db.query(Booking).filter_by(enquiry_id=enquiry.id).first():
            raise NegotiationError("This enquiry already has a confirmed booking", 409)
        enquiry.status = "accepted"
        enquiry.proposed_price = neg.proposed_price
        if enquiry.bundle_id:
            from ..models import ResourceBundle

            bundle = db.get(ResourceBundle, enquiry.bundle_id)
            if bundle:
                for item in bundle.items:
                    if item.enquiry_id == enquiry.id:
                        item.estimated_price = neg.proposed_price
                bundle.estimated_total = round(sum(i.estimated_price for i in bundle.items), 2)
                if bundle.budget is not None:
                    details = dict(bundle.details or {})
                    details["budget_difference"] = round(bundle.budget - bundle.estimated_total, 2)
                    bundle.details = details
        db.add(
            Booking(
                enquiry_id=enquiry.id,
                agreed_price=neg.proposed_price,
                status="confirmed",
                confirmation_status=approvals,
            )
        )
        db.commit()
        refresh_bundle_status(db, enquiry.bundle_id)
    db.commit()
    db.refresh(neg)
    return neg
