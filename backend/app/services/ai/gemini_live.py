"""Gemini Live API integration for real-time conversational streaming."""
import asyncio
import base64
import json
import logging
from typing import AsyncGenerator

import httpx

from ...config import settings

log = logging.getLogger("voice_exchange.ai")

GEMINI_LIVE_ENDPOINT = "https://generativelanguage.googleapis.com/v1alpha/models/gemini-2.0-flash-exp:streamGenerateContent"


class GeminiLiveSession:
    """Manages a live conversation session with Gemini."""
    
    def __init__(self, session_id: str, language: str = "en"):
        self.session_id = session_id
        self.language = language
        self.conversation_history: list[dict] = []
        self.client = httpx.AsyncClient(timeout=60.0)
        
    async def close(self):
        """Close the HTTP client."""
        await self.client.aclose()
    
    async def stream_message(
        self,
        user_message: str,
        system_prompt: str | None = None,
        images: list[tuple[bytes, str]] | None = None,
    ) -> AsyncGenerator[str, None]:
        """
        Send a message and stream the response.
        
        Yields chunks of the assistant's response text.
        """
        if not settings.ai_enabled:
            yield "AI is not enabled. Please configure GEMINI_API_KEY."
            return
        
        # Build the request body
        parts: list[dict] = []
        
        # Add images if provided
        for data, mime in images or []:
            parts.append({
                "inline_data": {
                    "mime_type": mime,
                    "data": base64.b64encode(data).decode()
                }
            })
        
        # Add the user message
        parts.append({"text": user_message})
        
        # Build messages array with history
        messages = []
        
        # Add conversation history
        for item in self.conversation_history[-8:]:  # Keep last 8 turns
            messages.append(item)
        
        # Add current user message
        messages.append({
            "role": "user",
            "parts": parts
        })
        
        # Build the request
        body = {
            "contents": messages,
            "generationConfig": {
                "temperature": 0.7,
                "topP": 0.95,
                "topK": 40,
                "maxOutputTokens": 1024,
            },
            "systemInstruction": {
                "parts": [{"text": system_prompt or self._get_default_system_prompt()}]
            }
        }
        
        # Stream the response
        try:
            async with self.client.stream(
                "POST",
                GEMINI_LIVE_ENDPOINT,
                json=body,
                headers={"x-goog-api-key": settings.gemini_api_key},
            ) as response:
                if response.status_code != 200:
                    error_text = await response.aread()
                    raise Exception(f"API error {response.status_code}: {error_text.decode()}")
                
                full_response = ""
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    
                    try:
                        data = json.loads(line)
                        
                        # Extract text from the response
                        if "candidates" in data and data["candidates"]:
                            candidate = data["candidates"][0]
                            if "content" in candidate and "parts" in candidate["content"]:
                                for part in candidate["content"]["parts"]:
                                    if "text" in part:
                                        text_chunk = part["text"]
                                        full_response += text_chunk
                                        yield text_chunk
                    except json.JSONDecodeError:
                        continue
                
                # Store the full response in history
                if full_response:
                    self.conversation_history.append({
                        "role": "user",
                        "parts": parts
                    })
                    self.conversation_history.append({
                        "role": "model",
                        "parts": [{"text": full_response}]
                    })
        
        except asyncio.TimeoutError:
            yield "Response timed out. Please try again."
        except Exception as e:
            log.exception("Gemini Live streaming failed")
            yield f"Error: {str(e)}"
    
    def _get_default_system_prompt(self) -> str:
        """Get the default system prompt based on language."""
        if self.language == "hi":
            return (
                "आप Vox हैं, VOICE EXCHANGE का voice सहायक। VOICE EXCHANGE बेंगलुरु में "
                "कमर्शियल किचन, कोल्ड स्टोरेज, वाहन, गोदाम, उपकरण, स्टूडियो, अपार्टमेंट, "
                "और रिटेल स्पेस किराए पर देता है। आप मित्रवत, सहायक हैं। "
                "हमेशा हिंदी में उत्तर दें। संक्षिप्त, प्राकृतिक वार्तालाप रखें।"
            )
        return (
            "You are Vox, the voice assistant of VOICE EXCHANGE, a marketplace for renting "
            "underused resources like commercial kitchens, cold storage, vehicles, warehouses, "
            "equipment, studios, apartments and retail spaces in Bengaluru. You are friendly, "
            "helpful, and conversational. Keep responses brief and natural."
        )
    
    def set_language(self, language: str):
        """Update the language for the session."""
        self.language = language


async def detect_language(text: str) -> str:
    """
    Detect the language of the input text.
    Returns 'hi' for Hindi, 'en' for English, or best guess.
    """
    if not text.strip():
        return "en"
    
    # Simple heuristic: check for Devanagari characters
    devanagari_range = range(0x0900, 0x097F)
    for char in text:
        if ord(char) in devanagari_range:
            return "hi"
    
    # Check for common English words
    english_words = {
        'the', 'a', 'an', 'and', 'or', 'but', 'in', 'is', 'are',
        'kitchen', 'storage', 'apartment', 'product', 'car', 'vehicle'
    }
    
    text_lower = text.lower()
    if any(word in text_lower for word in english_words):
        return "en"
    
    # Default to English
    return "en"
