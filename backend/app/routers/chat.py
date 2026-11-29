from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..models import ChatSession, User
from ..services import chat as chat_svc

router = APIRouter(prefix="/chat", tags=["chat"])


class ConfirmIn(BaseModel):
    session_id: str
    action_id: str
    decision: str  # confirm | cancel
    language: str | None = None  # the user's EN / हि preference: "en" or "hi"


@router.post("/message")
def message(
    text: str = Form(default=""),
    session_id: str | None = Form(default=None),
    duration_seconds: float | None = Form(default=None),
    language: str | None = Form(default=None),
    files: list[UploadFile] = File(default=[]),
    frames: list[UploadFile] = File(default=[]),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    text = text.strip()[:2000]
    if not text and not files:
        raise HTTPException(422, "Say or type something, or attach a photo or video.")
    sess = chat_svc.get_session(db, user, session_id)
    return chat_svc.handle_message(db, user, sess, text, files, frames, duration_seconds, language)


@router.post("/confirm")
def confirm(body: ConfirmIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.decision not in ("confirm", "cancel"):
        raise HTTPException(422, "decision must be confirm or cancel")
    sess = db.get(ChatSession, body.session_id)
    if not sess or sess.user_id != user.id:
        raise HTTPException(404, "Conversation not found")
    state = {**chat_svc.DEFAULT_STATE, **(sess.state or {})}
    pending = state.get("pending")
    if not pending or pending["id"] != body.action_id:
        raise HTTPException(409, "That confirmation is no longer pending")
    result = chat_svc.resolve_pending(db, user, state, body.decision)
    said = "Yes, go ahead." if body.decision == "confirm" else "Not now."
    lang = body.language if body.language in ("en", "hi") else state.get("lang", "en")
    state["lang"] = lang
    chat_svc.finalize_reply(result, said, state, lang)
    sess.state = dict(state)
    db.commit()
    result["session_id"] = sess.id
    return result
