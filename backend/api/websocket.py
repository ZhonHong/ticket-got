from __future__ import annotations

import logging
from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self):
        self._connections: dict[str, list[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, task_id: str = "global") -> None:
        """Accept and register a new websocket connection."""
        await websocket.accept()
        self._register(websocket, task_id)
        logger.info("WebSocket connected for channel: %s", task_id)

    def _register(self, websocket: WebSocket, task_id: str) -> None:
        """Register a websocket to a channel without accepting (for subscribe)."""
        if task_id not in self._connections:
            self._connections[task_id] = []
        if websocket not in self._connections[task_id]:
            self._connections[task_id].append(websocket)

    def subscribe(self, websocket: WebSocket, task_id: str) -> None:
        """Subscribe an already-connected websocket to an additional channel."""
        self._register(websocket, task_id)
        logger.info("WebSocket subscribed to channel: %s", task_id)

    def disconnect(self, websocket: WebSocket) -> None:
        """Remove a websocket from all channels."""
        for task_id in list(self._connections):
            self._connections[task_id] = [
                ws for ws in self._connections[task_id] if ws != websocket
            ]
            if not self._connections[task_id]:
                del self._connections[task_id]

    async def send_to_task(self, task_id: str, message: dict) -> None:
        """Send a message to all websockets subscribed to a task + global."""
        targets = set(self._connections.get(task_id, []))
        targets.update(self._connections.get("global", []))

        dead = []
        for ws in targets:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)

        for ws in dead:
            self.disconnect(ws)

    async def broadcast(self, message: dict) -> None:
        """Send a message to all connected websockets."""
        dead = []
        seen = set()
        for connections in self._connections.values():
            for ws in connections:
                if id(ws) not in seen:
                    seen.add(id(ws))
                    try:
                        await ws.send_json(message)
                    except Exception:
                        dead.append(ws)

        for ws in dead:
            self.disconnect(ws)


ws_manager = ConnectionManager()
