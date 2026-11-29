from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(200), unique=True)
    phone: Mapped[str | None] = mapped_column(String(30))
    user_type: Mapped[str] = mapped_column(String(20), default="buyer")  # provider | buyer
    location: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    __table_args__ = (CheckConstraint("user_type in ('provider','buyer','both')", name="ck_user_type"),)


class Resource(Base):
    __tablename__ = "resources"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    category: Mapped[str] = mapped_column(String(40), index=True, default="other")
    name: Mapped[str] = mapped_column(String(200), default="Untitled resource")
    description: Mapped[str] = mapped_column(Text, default="")
    city: Mapped[str] = mapped_column(String(80), default="Bengaluru")
    location: Mapped[str | None] = mapped_column(String(120), index=True)  # area
    lat: Mapped[float | None] = mapped_column(Float)
    lng: Mapped[float | None] = mapped_column(Float)
    capacity: Mapped[str | None] = mapped_column(String(120))
    price_amount: Mapped[float | None] = mapped_column(Float)
    price_unit: Mapped[str] = mapped_column(String(20), default="day")
    # Seller-private floor used only by the negotiation engine.
    min_price: Mapped[float | None] = mapped_column(Float)
    attributes: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    owner: Mapped[User] = relationship()
    listings: Mapped[list["Listing"]] = relationship(back_populates="resource", cascade="all, delete-orphan")
    availabilities: Mapped[list["Availability"]] = relationship(cascade="all, delete-orphan")
    utilisation: Mapped[list["UtilisationBlock"]] = relationship(cascade="all, delete-orphan")

    __table_args__ = (CheckConstraint("price_amount is null or price_amount >= 0", name="ck_price_nonneg"),)


class Listing(Base):
    __tablename__ = "listings"

    id: Mapped[int] = mapped_column(primary_key=True)
    resource_id: Mapped[int] = mapped_column(ForeignKey("resources.id"), index=True)
    availability: Mapped[dict] = mapped_column(JSON, default=dict)  # {days:[0-6], start:"HH:MM", end:"HH:MM", text}
    duration: Mapped[str | None] = mapped_column(String(80))
    visual_summary: Mapped[str | None] = mapped_column(Text)
    published: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)

    resource: Mapped[Resource] = relationship(back_populates="listings")
    media: Mapped[list["ListingMedia"]] = relationship(
        back_populates="listing", cascade="all, delete-orphan", order_by="ListingMedia.id"
    )


class ListingMedia(Base):
    __tablename__ = "listing_media"

    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id"), index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    media_type: Mapped[str] = mapped_column(String(10))  # image | video
    storage_key: Mapped[str] = mapped_column(String(200))
    original_filename: Mapped[str | None] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(60))
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    thumbnail_key: Mapped[str | None] = mapped_column(String(200))
    frame_keys: Mapped[list] = mapped_column(JSON, default=list)
    analysis: Mapped[dict | None] = mapped_column(JSON)  # cached AI analysis
    is_sample: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    listing: Mapped[Listing] = relationship(back_populates="media")

    __table_args__ = (CheckConstraint("media_type in ('image','video')", name="ck_media_type"),)


class Availability(Base):
    __tablename__ = "availabilities"

    id: Mapped[int] = mapped_column(primary_key=True)
    resource_id: Mapped[int] = mapped_column(ForeignKey("resources.id"), index=True)
    available_from: Mapped[datetime] = mapped_column(DateTime)
    available_to: Mapped[datetime] = mapped_column(DateTime)
    capacity: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | held | booked


class UtilisationBlock(Base):
    """Synthetic busy block used by Invisible Inventory (weekday 0=Mon)."""

    __tablename__ = "utilisation_blocks"

    id: Mapped[int] = mapped_column(primary_key=True)
    resource_id: Mapped[int] = mapped_column(ForeignKey("resources.id"), index=True)
    weekday: Mapped[int] = mapped_column(Integer)
    start_hour: Mapped[float] = mapped_column(Float)
    end_hour: Mapped[float] = mapped_column(Float)
    label: Mapped[str] = mapped_column(String(80), default="In use")


class ResourceBundle(Base):
    __tablename__ = "resource_bundles"

    id: Mapped[int] = mapped_column(primary_key=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    budget: Mapped[float | None] = mapped_column(Float)
    period_days: Mapped[int] = mapped_column(Integer, default=10)
    estimated_total: Mapped[float] = mapped_column(Float, default=0)
    feasibility_score: Mapped[float] = mapped_column(Float, default=0)
    details: Mapped[dict] = mapped_column(JSON, default=dict)  # gaps, overlap, geo
    status: Mapped[str] = mapped_column(String(30), default="proposed")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    items: Mapped[list["BundleItem"]] = relationship(cascade="all, delete-orphan", order_by="BundleItem.id")


class BundleItem(Base):
    __tablename__ = "bundle_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    bundle_id: Mapped[int] = mapped_column(ForeignKey("resource_bundles.id"), index=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id"))
    requirement: Mapped[str] = mapped_column(String(60))
    estimated_price: Mapped[float] = mapped_column(Float)
    availability_status: Mapped[str] = mapped_column(String(30), default="unknown")
    enquiry_id: Mapped[int | None] = mapped_column(ForeignKey("enquiries.id"))

    listing: Mapped[Listing] = relationship()


class Enquiry(Base):
    __tablename__ = "enquiries"

    id: Mapped[int] = mapped_column(primary_key=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id"), index=True)
    bundle_id: Mapped[int | None] = mapped_column(ForeignKey("resource_bundles.id"))
    requirement: Mapped[str] = mapped_column(Text, default="")
    proposed_price: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|accepted|declined|withdrawn
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    buyer: Mapped[User] = relationship()
    listing: Mapped[Listing] = relationship()


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(primary_key=True)
    enquiry_id: Mapped[int] = mapped_column(ForeignKey("enquiries.id"), unique=True)
    agreed_price: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | confirmed
    confirmation_status: Mapped[dict] = mapped_column(JSON, default=dict)  # {buyer: bool, seller: bool}
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Negotiation(Base):
    __tablename__ = "negotiations"

    id: Mapped[int] = mapped_column(primary_key=True)
    enquiry_id: Mapped[int] = mapped_column(ForeignKey("enquiries.id"), index=True)
    buyer_maximum: Mapped[float] = mapped_column(Float)
    seller_minimum: Mapped[float] = mapped_column(Float)
    asking_price: Mapped[float] = mapped_column(Float)
    proposed_price: Mapped[float | None] = mapped_column(Float)
    # open | proposed_agreement | no_deal | confirmed | rejected
    status: Mapped[str] = mapped_column(String(30), default="open")
    round_count: Mapped[int] = mapped_column(Integer, default=0)
    max_rounds: Mapped[int] = mapped_column(Integer, default=4)
    period_days: Mapped[int] = mapped_column(Integer, default=1)
    approvals: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    offers: Mapped[list["Offer"]] = relationship(cascade="all, delete-orphan", order_by="Offer.id")
    enquiry: Mapped[Enquiry] = relationship()


class Offer(Base):
    __tablename__ = "offers"

    id: Mapped[int] = mapped_column(primary_key=True)
    negotiation_id: Mapped[int] = mapped_column(ForeignKey("negotiations.id"), index=True)
    offered_by: Mapped[str] = mapped_column(String(10))  # buyer | seller
    amount: Mapped[float] = mapped_column(Float)
    message: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="offered")  # offered|countered|accepted|rejected
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class DemandRecord(Base):
    __tablename__ = "demand_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(String(40))
    location: Mapped[str] = mapped_column(String(120))
    demand_score: Mapped[float] = mapped_column(Float, default=0)
    supply_count: Mapped[int] = mapped_column(Integer, default=0)
    demand_count: Mapped[int] = mapped_column(Integer, default=0)
    recorded_at: Mapped[datetime] = mapped_column(DateTime)

    __table_args__ = (Index("ix_demand_cat_loc_date", "category", "location", "recorded_at"),)


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    state: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)
