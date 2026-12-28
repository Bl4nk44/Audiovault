import logging
from typing import Any
from uuid import UUID

import socketio
from fastapi import HTTPException

from app.core.dependencies import get_current_active_user, get_current_user
from app.db.database import AsyncSessionLocal


class SocketManager:
    def __init__(self):
        # Any origin may connect: the handshake needs an explicit token, not a cookie, so a foreign page gains nothing.
        self.sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins="*")
        # socketio_path='' because we will mount it at /socket.io, so the prefix is stripped
        self.app = socketio.ASGIApp(self.sio, socketio_path="")

        self.logger = logging.getLogger(__name__)

        @self.sio.event
        async def connect(sid, environ, auth):
            token = auth.get("token") if isinstance(auth, dict) else None
            if not isinstance(token, str):
                raise socketio.exceptions.ConnectionRefusedError("unauthorized")
            try:
                async with AsyncSessionLocal() as db:
                    user = get_current_active_user(await get_current_user(token, db))
            except HTTPException as e:
                raise socketio.exceptions.ConnectionRefusedError("unauthorized") from e

            await self.sio.enter_room(sid, str(user.id))
            self.logger.info(f"Socket connected: {sid}")

        @self.sio.event
        async def disconnect(sid):
            self.logger.info(f"Socket disconnected: {sid}")

    async def emit(self, event: str, data: Any, *, user_id: UUID):
        """Send an event to one user's connections. There is deliberately no broadcast."""
        await self.sio.emit(event, data, room=str(user_id))


socket_manager = SocketManager()
