"""Tests for the shared yt-dlp option helpers (proxy + cookies)."""

import os
import stat
from unittest.mock import patch

import pytest

from app.utils import ydl
from app.utils.ydl import apply_cookies, apply_proxy


@pytest.fixture(autouse=True)
def _clear_cookie_cache():
    ydl._private_cookie_copy.cache_clear()
    yield
    ydl._private_cookie_copy.cache_clear()


def test_apply_proxy_noop_when_unset():
    with patch("app.utils.ydl.settings") as mock_settings:
        mock_settings.DOWNLOAD_PROXY = None
        opts = {"quiet": True}
        result = apply_proxy(opts)
    assert "proxy" not in result
    assert result is opts  # returns the same dict


def test_apply_proxy_injects_proxy_when_set():
    with patch("app.utils.ydl.settings") as mock_settings:
        mock_settings.DOWNLOAD_PROXY = "socks5://10.0.0.1:1080"
        result = apply_proxy({"quiet": True})
    assert result["proxy"] == "socks5://10.0.0.1:1080"
    assert result["quiet"] is True


def test_apply_proxy_never_adds_cookies():
    with patch("app.utils.ydl.settings") as mock_settings:
        mock_settings.DOWNLOAD_PROXY = None
        mock_settings.YTDLP_COOKIES_FILE = "/run/secrets/youtube-cookies.txt"
        result = apply_proxy({})
    assert "cookiefile" not in result


def test_apply_cookies_noop_when_unset():
    with patch("app.utils.ydl.settings") as mock_settings:
        mock_settings.YTDLP_COOKIES_FILE = None
        opts = {"quiet": True}
        result = apply_cookies(opts)
    assert "cookiefile" not in result
    assert result is opts


def test_apply_cookies_uses_private_writable_copy(tmp_path):
    src = tmp_path / "cookies.txt"
    src.write_text("# Netscape HTTP Cookie File\n")
    src.chmod(0o444)  # mounted read-only in Docker

    with (
        patch("app.utils.ydl.settings") as mock_settings,
        patch("app.utils.ydl.tempfile.tempdir", str(tmp_path)),
    ):
        mock_settings.YTDLP_COOKIES_FILE = str(src)
        result = apply_cookies({})

    cookiefile = result["cookiefile"]
    assert cookiefile != str(src)  # yt-dlp writes cookies back; never touch the source
    assert os.path.basename(cookiefile).startswith("audiovault-ytdlp-cookies-")
    with open(cookiefile) as f:
        assert f.read() == "# Netscape HTTP Cookie File\n"
    assert stat.S_IMODE(os.stat(cookiefile).st_mode) == 0o600


def test_apply_cookies_skips_unreadable_file(tmp_path):
    with patch("app.utils.ydl.settings") as mock_settings:
        mock_settings.YTDLP_COOKIES_FILE = str(tmp_path / "missing.txt")
        result = apply_cookies({})
    assert "cookiefile" not in result
