"""WebSocket support for Gemini Live API real-time conversations."""
import asyncio
import json
import logging
from typing import AsyncGenerator

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..models import User, ChatSession
from ..config import settings
from ..services.ai.gemini_live import GeminiLiveSession, detect_language
from ..services import chat as chat_svc

router = APIRouter(prefix="/chat", tags=["chat"])
log = logging.getLogger("voice_exchange.chat_live")

# Store active WebSocket sessions
active_sessions: dict[str, GeminiLiveSession] = {}


@router.websocket("/ws/{session_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    session_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """WebSocket endpoint for real-time Gemini Live conversations."""
    
    # Verify session ownership
    db_session = db.get(ChatSession, session_id)
    if not db_session or db_session.user_id != user.id:
        await websocket.close(code=4004, reason="Session not found or unauthorized")
        return
    
    # Create or get the Gemini Live session
    if session_id not in active_sessions:
        language = await detect_language(db_session.state.get("last_message", "") if db_session.state else "")
        active_sessions[session_id] = GeminiLiveSession(session_id, language)
    
    live_session = active_sessions[session_id]
    await websocket.accept()
    
    try:
        while True:
            # Receive message from client
            data = await websocket.receive_text()
            message = json.loads(data)
            
            message_type = message.get("type", "message")
            
            if message_type == "close":
                break
            
            elif message_type == "language":
                # Update language for the session
                new_language = message.get("language", "en")
                live_session.set_language(new_language)
                await websocket.send_json({
                    "type": "language_changed",
                    "language": new_language
                })
            
            elif message_type == "message":
                user_message = message.get("text", "").strip()
                images = message.get("images", [])
                
                if not user_message:
                    await websocket.send_json({
                        "type": "error",
                        "error": "Message cannot be empty"
                    })
                    continue
                
                # Detect language from message
                detected_lang = await detect_language(user_message)
                if detected_lang != live_session.language:
                    live_session.set_language(detected_lang)
                
                # Get system prompt based on context
                state = {**chat_svc.DEFAULT_STATE, **(db_session.state or {})}
                system_prompt = _get_system_prompt(state, live_session.language)
                
                # Stream the response
                await websocket.send_json({
                    "type": "stream_start",
                    "timestamp": asyncio.get_event_loop().time()
                })
                
                try:
                    async for chunk in live_session.stream_message(
                        user_message,
                        system_prompt=system_prompt,
                        images=images if images else None,
                    ):
                        await websocket.send_json({
                            "type": "stream_chunk",
                            "text": chunk
                        })
                        await asyncio.sleep(0)  # Allow other tasks to run
                    
                    # Mark stream complete
                    await websocket.send_json({
                        "type": "stream_end",
                    })
                    
                    # Store message in chat session
                    state["history"] = state.get("history", [])
                    full_response = "".join(
                        h.get("assistant", "") for h in live_session.conversation_history[-2:]
                        if h.get("role") == "model"
                    )
                    state["history"].append({
                        "user": user_message,
                        "assistant": full_response[:300]
                    })
                    if len(state["history"]) > 10:
                        state["history"] = state["history"][-10:]
                    
                    db_session.state = dict(state)
                    db.commit()
                
                except Exception as e:
                    log.exception("Stream failed")
                    await websocket.send_json({
                        "type": "error",
                        "error": f"Failed to process message: {str(e)}"
                    })
    
    except WebSocketDisconnect:
        log.info(f"WebSocket client {session_id} disconnected")
    except Exception as e:
        log.exception("WebSocket error")
        await websocket.close(code=1011, reason=str(e))
    finally:
        # Clean up if this was the last reference
        if session_id in active_sessions:
            await active_sessions[session_id].close()
            del active_sessions[session_id]


def _get_system_prompt(state: dict, language: str) -> str:
    """Build system prompt based on conversation state and language."""
    if language == "hi":
        return (
            "आप Vox हैं, VOICE EXCHANGE का voice सहायक। VOICE EXCHANGE बेंगलुरु में "
            "कमर्शियल किचन, कोल्ड स्टोरेज, वाहन, गोदाम, उपकरण, स्टूडियो, अपार्टमेंट, "
            "रिटेल स्पेस, और उत्पाद किराए पर देता है। आप मित्रवत, सहायक हैं। "
            "हमेशा हिंदी में उत्तर दें। संक्षिप्त, प्राकृतिक वार्तालाप रखें।"
        )
    
    return (
        "You are Vox, the voice assistant of VOICE EXCHANGE, a marketplace for renting "
        "underused resources like commercial kitchens, cold storage, vehicles, warehouses, "
        "equipment, studios, apartments, retail spaces and products in Bengaluru. "
        "You are friendly, helpful, and conversational. Keep responses brief and natural."
    )
