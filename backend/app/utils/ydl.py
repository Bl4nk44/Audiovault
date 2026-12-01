"""Shared helpers for building yt-dlp options."""

import logging
import os
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.core.config import settings

logger = logging.getLogger(__name__)


def apply_proxy(ydl_opts: dict[str, Any]) -> dict[str, Any]:
    """Inject the configured DOWNLOAD_PROXY into yt-dlp options.

    No-op when DOWNLOAD_PROXY is unset. Returns the same dict so callers
    can use it inline: ``yt_dlp.YoutubeDL(apply_proxy(opts))``.
    """
    if settings.DOWNLOAD_PROXY:
        ydl_opts["proxy"] = settings.DOWNLOAD_PROXY
    return ydl_opts


@lru_cache(maxsize=1)
def _private_cookie_copy(source: str) -> str | None:
    """Copy the configured cookie file to a private, writable temp file.

    yt-dlp writes refreshed cookies back to ``cookiefile`` when it finishes, so
    pointing it at a read-only Docker mount fails, and pointing it at the user's
    own export would silently rewrite it. Copied once per process; mkstemp gives
    a random name, O_EXCL and mode 0600.
    """
    try:
        content = Path(source).read_bytes()
        fd, target = tempfile.mkstemp(prefix="audiovault-ytdlp-cookies-", suffix=".txt")
        with os.fdopen(fd, "wb") as dst:
            dst.write(content)
    except OSError:
        logger.warning("YTDLP_COOKIES_FILE could not be read or copied; continuing without cookies")
        return None
    return target


def apply_cookies(ydl_opts: dict[str, Any]) -> dict[str, Any]:
    """Inject the configured YTDLP_COOKIES_FILE into yt-dlp options.

    Only for media download/stream resolution. Never use it for metadata or
    playlist extraction of user-supplied URLs: the cookies belong to one
    account, and any user could otherwise list that account's private
    playlists (Liked videos, Watch later) through the app.
    """
    if settings.YTDLP_COOKIES_FILE:
        cookiefile = _private_cookie_copy(settings.YTDLP_COOKIES_FILE)
        if cookiefile:
            ydl_opts["cookiefile"] = cookiefile
    return ydl_opts
