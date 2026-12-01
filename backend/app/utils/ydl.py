"""Shared helpers for building yt-dlp options."""

import logging
import os
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.core.config import settings

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _private_cookie_copy(source: str) -> str | None:
    """Copy the configured cookie file to a private, writable temp file.

    yt-dlp writes refreshed cookies back to ``cookiefile`` when it finishes, so
    pointing it at a read-only Docker mount fails, and pointing it at the user's
    own export would silently rewrite it. Copied once per process.
    """
    try:
        content = Path(source).read_bytes()
    except OSError:
        logger.warning("YTDLP_COOKIES_FILE is set but not readable; continuing without cookies")
        return None
    target = os.path.join(tempfile.gettempdir(), "audiovault-ytdlp-cookies.txt")
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as dst:
        dst.write(content)
    os.chmod(target, 0o600)
    return target


def apply_network_options(ydl_opts: dict[str, Any]) -> dict[str, Any]:
    """Inject DOWNLOAD_PROXY and YTDLP_COOKIES_FILE into yt-dlp options.

    Both are optional; with neither set this is a no-op. Returns the same dict
    so callers can use it inline: ``yt_dlp.YoutubeDL(apply_network_options(opts))``.
    """
    if settings.DOWNLOAD_PROXY:
        ydl_opts["proxy"] = settings.DOWNLOAD_PROXY
    if settings.YTDLP_COOKIES_FILE:
        cookiefile = _private_cookie_copy(settings.YTDLP_COOKIES_FILE)
        if cookiefile:
            ydl_opts["cookiefile"] = cookiefile
    return ydl_opts
