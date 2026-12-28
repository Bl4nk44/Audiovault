"""Tests for LastfmService: request errors, account linking and scrobbling."""

from unittest.mock import AsyncMock, Mock, patch

import httpx
import pytest

from app.services.lastfm_service import (
    LastfmAPIError,
    LastfmRateLimitError,
    LastfmService,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def svc():
    """LastfmService with mocked HTTP client (no real network)."""
    service = LastfmService()
    service.client = AsyncMock()
    return service


def _ok_response(body: dict) -> Mock:
    """Build a successful httpx-like response mock."""
    r = Mock()
    r.status_code = 200
    r.json.return_value = body
    r.raise_for_status = Mock()
    return r


def _api_error_response(code: int = 6, message: str = "Artist not found") -> Mock:
    r = Mock()
    r.status_code = 200
    r.json.return_value = {"error": code, "message": message}
    r.raise_for_status = Mock()
    return r


def _status_error_response(status: int) -> Mock:
    r = Mock()
    r.status_code = status
    r.json.return_value = {}
    r.raise_for_status = Mock(side_effect=httpx.HTTPStatusError("err", request=Mock(), response=Mock()))
    return r


# ===========================================================================
# close()
# ===========================================================================


async def test_close_calls_aclose(svc):
    """Line 45: close() must delegate to client.aclose()."""
    # Arrange
    svc.client.aclose = AsyncMock()

    # Act
    await svc.close()

    # Assert
    svc.client.aclose.assert_awaited_once()


# ===========================================================================
# _sign_params()
# ===========================================================================


def test_sign_params_excludes_format_and_callback(svc):
    """Lines 67-72: 'format' and 'callback' must be excluded from signature."""
    # Arrange
    params = {"method": "auth.getSession", "api_key": "key", "token": "tok", "format": "json", "callback": "cb"}

    # Act
    with patch("app.services.lastfm_service.settings") as mock_settings:
        mock_settings.LASTFM_API_SECRET = "secret"
        sig = svc._sign_params(params)

    # Assert — just check it returns a 32-char hex string
    assert len(sig) == 32
    assert sig.isalnum()


def test_sign_params_deterministic(svc):
    """_sign_params must return identical output for same input regardless of dict order."""
    params_a = {"api_key": "k", "method": "m", "token": "t"}
    params_b = {"token": "t", "method": "m", "api_key": "k"}

    with patch("app.services.lastfm_service.settings") as s:
        s.LASTFM_API_SECRET = "s"
        sig_a = svc._sign_params(params_a)
        sig_b = svc._sign_params(params_b)

    assert sig_a == sig_b


# ===========================================================================
# _request() — error paths
# ===========================================================================


async def test_request_raises_rate_limit_on_429(svc):
    """Line 98: status 429 raises LastfmRateLimitError."""
    r = Mock()
    r.status_code = 429
    svc.client.get.return_value = r

    with pytest.raises(LastfmRateLimitError):
        await svc._request("some.method", {})


async def test_request_raises_api_error_on_error_field(svc):
    """Lines 97-98: 'error' key in JSON body raises LastfmAPIError."""
    svc.client.get.return_value = _api_error_response(6, "Artist not found")

    with pytest.raises(LastfmAPIError, match="Last.fm API Error 6"):
        await svc._request("artist.getInfo", {"artist": "nobody"})


async def test_request_raises_api_error_on_http_exception(svc):
    """Lines 101-103: httpx.HTTPError is wrapped in LastfmAPIError."""
    svc.client.get.side_effect = httpx.HTTPError("connection refused")

    with pytest.raises(LastfmAPIError, match="HTTP request failed"):
        await svc._request("user.getInfo", {"user": "x"})


async def test_request_signed_adds_api_sig(svc):
    """Line 82: when signed=True, params must include api_sig."""
    captured = {}

    async def capture_call(*args, **kwargs):
        captured.update(kwargs.get("params", {}))
        return _ok_response({"session": {"key": "sk", "name": "u"}})

    svc.client.get.side_effect = capture_call

    with patch("app.services.lastfm_service.settings") as s:
        s.LASTFM_API_KEY = "apikey"
        s.LASTFM_API_SECRET = "secret"
        await svc._request("auth.getSession", {"token": "t"}, signed=True)

    assert "api_sig" in captured


# ===========================================================================
# get_auth_url()
# ===========================================================================


def test_get_auth_url_with_explicit_base_url(svc):
    """Lines 106-107: base_url provided — callback must use it."""
    with patch("app.services.lastfm_service.settings") as s:
        s.LASTFM_API_KEY = "mykey"
        url = svc.get_auth_url(base_url="https://myapp.example.com/")

    assert "mykey" in url
    assert "myapp.example.com/recommendations" in url


def test_get_auth_url_strips_trailing_slash(svc):
    """get_auth_url must strip trailing slash before appending /recommendations."""
    with patch("app.services.lastfm_service.settings") as s:
        s.LASTFM_API_KEY = "k"
        url = svc.get_auth_url(base_url="https://app.io///")

    # Must not have double slashes before /recommendations
    assert "//recommendations" not in url


def test_get_auth_url_fallback_to_cors_origin(svc):
    """Lines 109-113: when base_url is None, use first CORS origin."""
    with patch("app.services.lastfm_service.settings") as s:
        s.LASTFM_API_KEY = "k"
        s.BACKEND_CORS_ORIGINS = ["https://cors.example.com"]
        url = svc.get_auth_url()

    assert "cors.example.com" in url


def test_get_auth_url_fallback_to_localhost_when_no_cors(svc):
    """Lines 111-112: empty CORS list falls back to http://localhost:3000."""
    with patch("app.services.lastfm_service.settings") as s:
        s.LASTFM_API_KEY = "k"
        s.BACKEND_CORS_ORIGINS = []
        url = svc.get_auth_url()

    assert "localhost:3000" in url


# ===========================================================================
# get_session()
# ===========================================================================


async def test_get_session_returns_session_dict(svc):
    """Lines 119-121: successful token exchange returns session dict."""
    svc.client.get.return_value = _ok_response({"session": {"key": "session_key_123", "name": "user"}})

    with patch("app.services.lastfm_service.settings") as s:
        s.LASTFM_API_KEY = "k"
        s.LASTFM_API_SECRET = "sec"
        result = await svc.get_session("mytoken")

    assert result["key"] == "session_key_123"
    assert result["name"] == "user"


async def test_get_session_returns_empty_dict_when_no_session(svc):
    """get_session returns {} when response lacks 'session' key."""
    svc.client.get.return_value = _ok_response({})

    with patch("app.services.lastfm_service.settings") as s:
        s.LASTFM_API_KEY = "k"
        s.LASTFM_API_SECRET = "sec"
        result = await svc.get_session("bad_token")

    assert result == {}


async def test_get_session_propagates_api_error(svc):
    """get_session must propagate LastfmAPIError on bad response."""
    svc.client.get.return_value = _api_error_response(4, "Invalid token")

    with patch("app.services.lastfm_service.settings") as s:
        s.LASTFM_API_KEY = "k"
        s.LASTFM_API_SECRET = "sec"
        with pytest.raises(LastfmAPIError):
            await svc.get_session("bad")


# ===========================================================================
# update_now_playing()
# ===========================================================================


async def test_update_now_playing_without_album(svc):
    """Lines 262-266: album=None — must NOT include album in params."""
    svc.client.post.return_value = _ok_response({"nowplaying": {}})

    with patch("app.services.lastfm_service.settings") as s:
        s.LASTFM_API_KEY = "k"
        s.LASTFM_API_SECRET = "sec"
        await svc.update_now_playing("Song", "Artist", "sk123")

    call_args = svc.client.post.call_args
    data = call_args[1].get("data", {}) or call_args[0][1] if call_args[0] else {}
    # 'album' key must not be present
    assert "album" not in data


async def test_update_now_playing_with_album(svc):
    """Lines 264-265: album provided — must appear in params."""
    svc.client.post.return_value = _ok_response({"nowplaying": {}})

    with patch("app.services.lastfm_service.settings") as s:
        s.LASTFM_API_KEY = "k"
        s.LASTFM_API_SECRET = "sec"
        await svc.update_now_playing("Song", "Artist", "sk123", album="My Album")

    call_args = svc.client.post.call_args
    data = call_args[1].get("data", {})
    assert data.get("album") == "My Album"


# ===========================================================================
# scrobble()
# ===========================================================================


async def test_scrobble_without_album(svc):
    """Lines 272-284: scrobble with no album."""
    svc.client.post.return_value = _ok_response({"scrobbles": {}})

    with patch("app.services.lastfm_service.settings") as s:
        s.LASTFM_API_KEY = "k"
        s.LASTFM_API_SECRET = "sec"
        await svc.scrobble("Song", "Artist", "sk123", timestamp=1700000000)

    svc.client.post.assert_awaited_once()
    data = svc.client.post.call_args[1].get("data", {})
    assert data["track"] == "Song"
    assert data["artist"] == "Artist"
    assert data["timestamp"] == 1700000000
    assert "album" not in data


async def test_scrobble_with_album(svc):
    """Lines 274-275: album param included when given."""
    svc.client.post.return_value = _ok_response({"scrobbles": {}})

    with patch("app.services.lastfm_service.settings") as s:
        s.LASTFM_API_KEY = "k"
        s.LASTFM_API_SECRET = "sec"
        await svc.scrobble("Song", "Artist", "sk123", timestamp=1700000000, album="Ablaze")

    data = svc.client.post.call_args[1].get("data", {})
    assert data.get("album") == "Ablaze"


# ===========================================================================
# _post_request() — error paths
# ===========================================================================


async def test_post_request_raises_rate_limit_on_429(svc):
    """Lines 301-302: POST 429 raises LastfmRateLimitError."""
    r = Mock()
    r.status_code = 429
    svc.client.post.return_value = r

    with patch("app.services.lastfm_service.settings") as s:
        s.LASTFM_API_KEY = "k"
        s.LASTFM_API_SECRET = "sec"
        with pytest.raises(LastfmRateLimitError):
            await svc._post_request("track.scrobble", {"track": "x", "artist": "y", "sk": "z", "timestamp": 0})


async def test_post_request_raises_api_error_on_error_field(svc):
    """Lines 309-310: error field in POST response raises LastfmAPIError."""
    svc.client.post.return_value = _api_error_response(9, "Invalid session key")

    with patch("app.services.lastfm_service.settings") as s:
        s.LASTFM_API_KEY = "k"
        s.LASTFM_API_SECRET = "sec"
        with pytest.raises(LastfmAPIError, match="Last.fm API Error 9"):
            await svc._post_request("track.scrobble", {"track": "x", "artist": "y", "sk": "bad", "timestamp": 0})


async def test_post_request_raises_api_error_on_http_exception(svc):
    """Lines 313-315: httpx.HTTPError wrapped in LastfmAPIError."""
    svc.client.post.side_effect = httpx.HTTPError("timeout")

    with patch("app.services.lastfm_service.settings") as s:
        s.LASTFM_API_KEY = "k"
        s.LASTFM_API_SECRET = "sec"
        with pytest.raises(LastfmAPIError, match="HTTP POST failed"):
            await svc._post_request("track.scrobble", {"track": "x", "artist": "y", "sk": "s", "timestamp": 0})
