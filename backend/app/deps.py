from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from .db import get_db
from .models import User


def optional_user(x_user_id: int | None = Header(default=None), db: Session = Depends(get_db)) -> User | None:
    if x_user_id is None:
        return None
    return db.get(User, x_user_id)


def current_user(user: User | None = Depends(optional_user)) -> User:
    if user is None:
        raise HTTPException(401, "Select a demo user (X-User-Id header)")
    return user
