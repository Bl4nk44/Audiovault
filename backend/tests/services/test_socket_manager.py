"""Socket.IO authentication and per-user event delivery."""

import uuid
from unittest.mock import AsyncMock, patch

import pytest
from socketio.exceptions import ConnectionRefusedError as SocketRefusedError

from app.core.security import create_access_token, create_refresh_token
from app.models.user import User
from app.services.socket_manager import SocketManager
from tests.conftest import TestingSessionLocal


@pytest.fixture
def manager():
    manager = SocketManager()
    manager.sio.enter_room = AsyncMock()
    with patch("app.services.socket_manager.AsyncSessionLocal", TestingSessionLocal):
        yield manager


async def _create_user(db_session, is_active: bool = True) -> User:
    name = f"user_{uuid.uuid4().hex[:8]}"
    user = User(username=name, email=f"{name}@example.com", hashed_password="x", is_active=is_active)
    db_session.add(user)
    await db_session.commit()
    return user


def _connect(manager: SocketManager, auth):
    return manager.sio.handlers["/"]["connect"]("sid_abc", {}, auth)


@pytest.mark.asyncio
async def test_connect_joins_own_user_room(manager, db_session):
    user = await _create_user(db_session)

    await _connect(manager, {"token": create_access_token(user.id)})

    manager.sio.enter_room.assert_awaited_once_with("sid_abc", str(user.id))


@pytest.mark.asyncio
@pytest.mark.parametrize("auth", [None, {}, "token", {"token": None}, {"token": 1}, {"token": "garbage"}])
async def test_connect_refuses_missing_or_malformed_token(manager, db_session, auth):
    with pytest.raises(SocketRefusedError):
        await _connect(manager, auth)
    manager.sio.enter_room.assert_not_awaited()


@pytest.mark.asyncio
async def test_connect_refuses_refresh_token(manager, db_session):
    user = await _create_user(db_session)
    with pytest.raises(SocketRefusedError):
        await _connect(manager, {"token": create_refresh_token(user.id)})


@pytest.mark.asyncio
async def test_connect_refuses_unknown_user(manager, db_session):
    with pytest.raises(SocketRefusedError):
        await _connect(manager, {"token": create_access_token(uuid.uuid4())})


@pytest.mark.asyncio
async def test_connect_refuses_inactive_user(manager, db_session):
    user = await _create_user(db_session, is_active=False)
    with pytest.raises(SocketRefusedError):
        await _connect(manager, {"token": create_access_token(user.id)})


@pytest.mark.asyncio
async def test_disconnect_handler(manager):
    await manager.sio.handlers["/"]["disconnect"]("sid_abc")


@pytest.mark.asyncio
async def test_emit_targets_only_the_user_room(manager):
    manager.sio.emit = AsyncMock()
    user_id = uuid.uuid4()

    await manager.emit("download:progress", {"key": "val"}, user_id=user_id)

    manager.sio.emit.assert_awaited_once_with("download:progress", {"key": "val"}, room=str(user_id))


@pytest.mark.asyncio
async def test_emit_without_user_is_rejected(manager):
    with pytest.raises(TypeError):
        await manager.emit("download:progress", {})
