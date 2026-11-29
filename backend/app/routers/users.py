from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..serializers import user_out

router = APIRouter(prefix="/users", tags=["users"])


class UserIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    phone: str | None = Field(default=None, max_length=30)
    user_type: str = Field(default="buyer", pattern="^(provider|buyer|both)$")
    location: str | None = Field(default=None, max_length=120)


@router.get("")
def list_users(db: Session = Depends(get_db)):
    return [user_out(u) for u in db.execute(select(User).order_by(User.id)).scalars()]


@router.post("", status_code=201)
def create_user(body: UserIn, db: Session = Depends(get_db)):
    if db.execute(select(User).where(User.email == body.email)).scalar():
        raise HTTPException(409, "Email already registered")
    u = User(**body.model_dump())
    db.add(u)
    db.commit()
    return user_out(u)


@router.get("/{user_id}")
def get_user(user_id: int, db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    return user_out(u)
