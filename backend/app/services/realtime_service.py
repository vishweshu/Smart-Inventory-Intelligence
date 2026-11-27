import asyncio
import json
from typing import Any, Dict, Set
from fastapi import WebSocket


class RealtimeHub:
    """Broadcasts live inventory, event, alert, and proposal updates to connected WebSocket/SSE clients."""

    def __init__(self) -> None:
        self._websockets: Set[WebSocket] = set()
        self._sse_queues: Set[asyncio.Queue] = set()

    async def connect_ws(self, ws: WebSocket) -> None:
        await ws.accept()
        self._websockets.add(ws)

    def disconnect_ws(self, ws: WebSocket) -> None:
        self._websockets.discard(ws)

    def subscribe_sse(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._sse_queues.add(q)
        return q

    def unsubscribe_sse(self, q: asyncio.Queue) -> None:
        self._sse_queues.discard(q)

    async def broadcast(self, topic: str, payload: Dict[str, Any]) -> None:
        message = json.dumps({"topic": topic, "payload": payload}, default=str)
        dead_ws = []
        for ws in list(self._websockets):
            try:
                await ws.send_text(message)
            except Exception:
                dead_ws.append(ws)
        for ws in dead_ws:
            self._websockets.discard(ws)

        for q in list(self._sse_queues):
            try:
                if q.full():
                    q.get_nowait()
                q.put_nowait(message)
            except Exception:
                pass

    def publish_sync(self, topic: str, payload: Dict[str, Any]) -> None:
        message = json.dumps({"topic": topic, "payload": payload}, default=str)
        for q in list(self._sse_queues):
            try:
                if q.full():
                    q.get_nowait()
                q.put_nowait(message)
            except Exception:
                pass


realtime_hub = RealtimeHub()
