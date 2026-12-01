"""Tests for the shared yt-dlp network option helper (proxy + cookies)."""

import os
import stat
from unittest.mock import patch

import pytest

from app.utils import ydl
from app.utils.ydl import apply_network_options


@pytest.fixture(autouse=True)
def _clear_cookie_cache():
    ydl._private_cookie_copy.cache_clear()
    yield
    ydl._private_cookie_copy.cache_clear()


def _settings(mock_settings, proxy=None, cookies=None):
    mock_settings.DOWNLOAD_PROXY = proxy
    mock_settings.YTDLP_COOKIES_FILE = cookies


def test_noop_when_unset():
    with patch("app.utils.ydl.settings") as mock_settings:
        _settings(mock_settings)
        opts = {"quiet": True}
        result = apply_network_options(opts)
    assert "proxy" not in result
    assert "cookiefile" not in result
    assert result is opts  # returns the same dict


def test_injects_proxy_when_set():
    with patch("app.utils.ydl.settings") as mock_settings:
        _settings(mock_settings, proxy="socks5://10.0.0.1:1080")
        result = apply_network_options({"quiet": True})
    assert result["proxy"] == "socks5://10.0.0.1:1080"
    assert result["quiet"] is True


def test_injects_private_writable_cookie_copy(tmp_path):
    src = tmp_path / "cookies.txt"
    src.write_text("# Netscape HTTP Cookie File\n")
    src.chmod(0o444)  # mounted read-only in Docker

    with (
        patch("app.utils.ydl.settings") as mock_settings,
        patch("app.utils.ydl.tempfile.gettempdir", return_value=str(tmp_path)),
    ):
        _settings(mock_settings, cookies=str(src))
        result = apply_network_options({})

    cookiefile = result["cookiefile"]
    assert cookiefile != str(src)  # yt-dlp writes cookies back; never touch the source
    assert open(cookiefile).read() == "# Netscape HTTP Cookie File\n"
    assert stat.S_IMODE(os.stat(cookiefile).st_mode) == 0o600


def test_missing_cookie_file_is_skipped(tmp_path):
    with patch("app.utils.ydl.settings") as mock_settings:
        _settings(mock_settings, cookies=str(tmp_path / "missing.txt"))
        result = apply_network_options({})
    assert "cookiefile" not in result
