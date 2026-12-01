"""Tests for YTDLP_COOKIES_FILE setting validation."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_cookies_file_default_none():
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.YTDLP_COOKIES_FILE is None


def test_cookies_file_empty_string_becomes_none():
    s = Settings(_env_file=None, YTDLP_COOKIES_FILE="")  # type: ignore[call-arg]
    assert s.YTDLP_COOKIES_FILE is None


def test_cookies_file_absolute_path_is_normalized():
    s = Settings(_env_file=None, YTDLP_COOKIES_FILE="/run/secrets//x/../cookies.txt")  # type: ignore[call-arg]
    assert s.YTDLP_COOKIES_FILE == "/run/secrets/cookies.txt"


def test_cookies_file_relative_path_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, YTDLP_COOKIES_FILE="cookies.txt")  # type: ignore[call-arg]
