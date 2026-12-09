import asyncio
import json
from typing import AsyncGenerator
from core.config import STREAM_CHUNK_WORDS, STREAM_DELAY_SECONDS

def sse_event(event: str, data) -> str:
    """Formate un événement compatible Server-Sent Events."""
    if not isinstance(data, str):
        data = json.dumps(data, ensure_ascii=False)
    return f'event: {event}\ndata: {data}\n\n'

async def stream_text_as_sse(text: str) -> AsyncGenerator[str, None]:
    """Découpe un texte en petits événements SSE."""
    words = text.split()
    if not words:
        yield sse_event('token', '')
        return
    for i in range(0, len(words), STREAM_CHUNK_WORDS):
        chunk = ' '.join(words[i:i + STREAM_CHUNK_WORDS])
        yield sse_event('token', chunk + ' ')
        await asyncio.sleep(STREAM_DELAY_SECONDS)
