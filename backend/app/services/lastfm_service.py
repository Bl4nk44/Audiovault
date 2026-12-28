import asyncio
import hashlib
import logging
import time
from typing import Any

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

# Rate limiter constants
MAX_REQUESTS_PER_SECOND = 5
RATE_WINDOW_SECONDS = 1.0


class LastfmError(Exception):
    pass


class LastfmAPIError(LastfmError):
    pass


class LastfmRateLimitError(LastfmAPIError):
    pass


class LastfmService:
    """Account linking and scrobbling.

    Nothing is read back from Last.fm: since 2026-12-01 API keys of accounts without
    Last.fm Pro may only call the auth and scrobble methods.
    """

    BASE_URL = "https://ws.audioscrobbler.com/2.0/"

    # Class-level rate limiter (shared across instances)
    _request_times: list = []
    _rate_lock = asyncio.Lock()

    def __init__(self):
        self.client = httpx.AsyncClient(base_url=self.BASE_URL, timeout=10.0)

    async def close(self):
        await self.client.aclose()

    async def _rate_limit(self):
        """Enforce rate limiting: max 5 requests per second."""
        async with LastfmService._rate_lock:
            now = time.monotonic()
            # Remove timestamps older than 1 second
            LastfmService._request_times = [t for t in LastfmService._request_times if now - t < RATE_WINDOW_SECONDS]

            if len(LastfmService._request_times) >= MAX_REQUESTS_PER_SECOND:
                # Calculate wait time until oldest request expires
                oldest = min(LastfmService._request_times)
                wait_time = RATE_WINDOW_SECONDS - (now - oldest)
                if wait_time > 0:
                    logger.debug(f"Rate limiting: waiting {wait_time:.3f}s")
                    await asyncio.sleep(wait_time)

            # Record this request
            LastfmService._request_times.append(time.monotonic())

    def _sign_params(self, params: dict[str, Any]) -> str:
        """Calculate api_sig for Last.fm API."""
        sig_params = {k: v for k, v in params.items() if k not in ("format", "callback")}
        sorted_params = sorted(sig_params.items())
        sig_str = "".join(f"{k}{v}" for k, v in sorted_params)
        sig_str += str(settings.LASTFM_API_SECRET or "")
        # nosemgrep: python.lang.security.audit.md5-used-as-password.md5-used-as-password, md5-used-as-password
        return hashlib.md5(sig_str.encode("utf-8")).hexdigest()  # nosec B324  # noqa: S324

    async def _request(self, method: str, params: dict[str, Any], signed: bool = False) -> dict[str, Any]:
        # Apply rate limiting before each request
        await self._rate_limit()

        params["method"] = method
        params["api_key"] = settings.LASTFM_API_KEY

        if signed:
            params["api_sig"] = self._sign_params(params)

        params["format"] = "json"

        try:
            response = await self.client.get("/", params=params)

            if response.status_code == 429:
                raise LastfmRateLimitError("Rate limit exceeded")

            response.raise_for_status()
            data = response.json()

            logger.debug(f"Last.fm response for {method}: {data}")

            if "error" in data:
                raise LastfmAPIError(f"Last.fm API Error {data['error']}: {data.get('message', 'Unknown error')}")

            return data
        except httpx.HTTPError as e:
            logger.error(f"Last.fm request failed: {e}")
            raise LastfmAPIError(f"HTTP request failed: {str(e)}") from e

    def get_auth_url(self, base_url: str | None = None) -> str:
        if base_url:
            callback_base = base_url.rstrip("/")
        else:
            # Fallback to first CORS origin
            origins = list(settings.BACKEND_CORS_ORIGINS)
            callback_base = origins[0] if origins else "http://localhost:3000"
        callback_url = f"{callback_base}/recommendations"
        return f"https://www.last.fm/api/auth/?api_key={settings.LASTFM_API_KEY}&cb={callback_url}"

    async def get_session(self, token: str) -> dict[str, Any]:
        """Exchange token for session."""
        # Note: _request adds api_key
        # We just pass additional params.
        params = {"token": token}
        data = await self._request("auth.getSession", params, signed=True)
        return data.get("session", {})

    async def update_now_playing(self, track: str, artist: str, session_key: str, album: str | None = None) -> None:
        params = {"track": track, "artist": artist, "sk": session_key}
        if album:
            params["album"] = album

        await self._post_request("track.updateNowPlaying", params, signed=True)

    async def scrobble(
        self, track: str, artist: str, session_key: str, timestamp: int, album: str | None = None
    ) -> None:
        # Last.fm requires POST for scrobbling
        params = {"track": track, "artist": artist, "timestamp": timestamp, "sk": session_key}
        if album:
            params["album"] = album

        # We need to ensure _request handles POST correctly or create a new _post_request
        # Currently _request uses get.
        # Modifying _request to support POST would be better.

        # But wait, scrobbling requires POST. existing _request does GET.
        # Let's add a _post_request or modify _request.

        # I'll implement _post_request helper
        await self._post_request("track.scrobble", params, signed=True)

    async def _post_request(self, method: str, params: dict[str, Any], signed: bool = True) -> dict[str, Any]:
        """Send a POST request to Last.fm API."""
        params["method"] = method
        params["api_key"] = settings.LASTFM_API_KEY

        if signed:
            params["api_sig"] = self._sign_params(params)

        params["format"] = "json"

        # Last.fm POST body should contain the params (x-www-form-urlencoded usually, but passing as data work)

        try:
            response = await self.client.post("/", data=params)

            if response.status_code == 429:
                raise LastfmRateLimitError("Rate limit exceeded")

            response.raise_for_status()
            data = response.json()

            logger.debug(f"Last.fm POST response for {method}: {data}")

            if "error" in data:
                raise LastfmAPIError(f"Last.fm API Error {data['error']}: {data.get('message', 'Unknown error')}")

            return data
        except httpx.HTTPError as e:
            logger.error(f"Last.fm POST failed: {e}")
            raise LastfmAPIError(f"HTTP POST failed: {str(e)}") from e
