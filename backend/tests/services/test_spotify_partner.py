"""Tests for spotify_partner.py — module-level helpers and SpotifyPartnerClient."""

import base64
import json
import time
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.services.spotify_partner import (
    SpotifyPartnerClient,
    _browser_headers,
    _derive_totp_secret,
    _jitter,
    _totp,
    _ua,
)

# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------


def test_ua_returns_string():
    result = _ua()
    assert isinstance(result, str)
    assert "Mozilla" in result


def test_browser_headers_keys():
    headers = _browser_headers("Mozilla/5.0 Test")
    assert "User-Agent" in headers
    assert "Origin" in headers
    assert "Referer" in headers
    assert "Accept" in headers
    assert headers["User-Agent"] == "Mozilla/5.0 Test"


def test_browser_headers_custom_origin():
    headers = _browser_headers("UA", origin="https://example.com")
    assert headers["Origin"] == "https://example.com"
    assert headers["Referer"] == "https://example.com/"


def test_totp_returns_six_digits():
    secret = base64.b32encode(b"testsecretkey123").decode().rstrip("=")
    code = _totp(secret)
    assert len(code) == 6
    assert code.isdigit()


def test_derive_totp_secret_returns_string():
    raw = bytearray([1, 2, 3, 4, 5, 6, 7, 8])
    result = _derive_totp_secret(raw)
    assert isinstance(result, str)
    assert len(result) > 0


@pytest.mark.asyncio
async def test_jitter_completes():
    with patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        await _jitter()
    mock_sleep.assert_called_once()
    delay = mock_sleep.call_args[0][0]
    assert 0.15 <= delay <= 0.6


# ---------------------------------------------------------------------------
# SpotifyPartnerClient init
# ---------------------------------------------------------------------------


def test_client_init():
    client = SpotifyPartnerClient()
    assert client._access_token == ""
    assert client._client_token == ""
    assert isinstance(client._graphql_hashes, dict)
    assert "fetchPlaylist" in client._graphql_hashes


# ---------------------------------------------------------------------------
# _refresh_totp_secret
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_refresh_totp_secret():
    client = SpotifyPartnerClient()
    secrets_data = {"1": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]}

    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = secrets_data

    mock_http = MagicMock()
    mock_http.__aenter__ = AsyncMock(return_value=mock_http)
    mock_http.__aexit__ = AsyncMock(return_value=False)
    mock_http.get = AsyncMock(return_value=mock_resp)

    with patch("httpx.AsyncClient", return_value=mock_http):
        await client._refresh_totp_secret()

    assert client._totp_secret != ""
    assert client._totp_version == "1"
    assert client._totp_secret_expires > time.time()


# ---------------------------------------------------------------------------
# _refresh_access_token
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_refresh_access_token():
    client = SpotifyPartnerClient()
    client._totp_secret = base64.b32encode(b"testsecret12345").decode().rstrip("=")
    client._totp_secret_expires = time.time() + 3600
    client._totp_version = "1"

    token_data = {
        "accessToken": "test_access_token",
        "clientId": "test_client_id",
        "accessTokenExpirationTimestampMs": (time.time() + 3600) * 1000,
    }

    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = token_data

    mock_http = MagicMock()
    mock_http.__aenter__ = AsyncMock(return_value=mock_http)
    mock_http.__aexit__ = AsyncMock(return_value=False)
    mock_http.get = AsyncMock(return_value=mock_resp)

    with patch("httpx.AsyncClient", return_value=mock_http):
        await client._refresh_access_token()

    assert client._access_token == "test_access_token"
    assert client._client_id == "test_client_id"


@pytest.mark.asyncio
async def test_refresh_access_token_calls_totp_refresh_when_stale():
    client = SpotifyPartnerClient()
    client._totp_secret = ""  # stale

    with patch.object(client, "_refresh_totp_secret", new_callable=AsyncMock) as mock_totp:
        mock_totp.side_effect = Exception("TOTP refresh called")
        with pytest.raises(Exception, match="TOTP refresh called"):
            await client._refresh_access_token()

    mock_totp.assert_called_once()


# ---------------------------------------------------------------------------
# _refresh_client_token
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_refresh_client_token():
    import secrets as _secrets

    client = SpotifyPartnerClient()
    client._client_id = "test_id"

    expected = _secrets.token_urlsafe(16)
    token_data = {"granted_token": {"token": expected}}

    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = token_data

    mock_http = MagicMock()
    mock_http.__aenter__ = AsyncMock(return_value=mock_http)
    mock_http.__aexit__ = AsyncMock(return_value=False)
    mock_http.post = AsyncMock(return_value=mock_resp)

    with patch("httpx.AsyncClient", return_value=mock_http):
        await client._refresh_client_token()

    assert client._client_token == expected
    assert client._client_token_expires > time.time()


# ---------------------------------------------------------------------------
# _ensure_auth
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ensure_auth_refreshes_when_expired():
    client = SpotifyPartnerClient()
    client._access_token = ""
    client._client_token = ""

    with (
        patch.object(client, "_refresh_access_token", new_callable=AsyncMock) as mock_at,
        patch.object(client, "_refresh_client_token", new_callable=AsyncMock) as mock_ct,
    ):
        await client._ensure_auth()

    mock_at.assert_called_once()
    mock_ct.assert_called_once()


@pytest.mark.asyncio
async def test_ensure_auth_skips_when_valid():
    client = SpotifyPartnerClient()
    client._access_token = "valid_token"
    client._access_token_expires = time.time() + 3600
    client._client_token = "valid_client_token"
    client._client_token_expires = time.time() + 3600

    with (
        patch.object(client, "_refresh_access_token", new_callable=AsyncMock) as mock_at,
        patch.object(client, "_refresh_client_token", new_callable=AsyncMock) as mock_ct,
    ):
        await client._ensure_auth()

    mock_at.assert_not_called()
    mock_ct.assert_not_called()


# ---------------------------------------------------------------------------
# _get_hash / _find_hash_in_js
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_hash_known_operation():
    client = SpotifyPartnerClient()
    h = await client._get_hash("fetchPlaylist")
    assert len(h) == 64  # known hash present in _KNOWN_HASHES


@pytest.mark.asyncio
async def test_get_hash_unknown_operation():
    client = SpotifyPartnerClient()
    with patch.object(client, "_find_hash_in_js", new_callable=AsyncMock, return_value="abc123") as mock_find:
        result = await client._get_hash("unknownOperation")
    mock_find.assert_called_once_with("unknownOperation")
    assert result == "abc123"


@pytest.mark.asyncio
async def test_find_hash_in_js_returns_empty_on_failure():
    client = SpotifyPartnerClient()

    mock_resp = MagicMock()
    mock_resp.text = "<html>no js urls here</html>"

    mock_http = MagicMock()
    mock_http.__aenter__ = AsyncMock(return_value=mock_http)
    mock_http.__aexit__ = AsyncMock(return_value=False)
    mock_http.get = AsyncMock(return_value=mock_resp)

    with patch("httpx.AsyncClient", return_value=mock_http):
        result = await client._find_hash_in_js("fetchPlaylist")

    assert result == ""


# ---------------------------------------------------------------------------
# _query
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_success():
    client = SpotifyPartnerClient()
    client._access_token = "tok"
    client._access_token_expires = time.time() + 3600
    client._client_token = "ctok"
    client._client_token_expires = time.time() + 3600

    expected: dict = {"data": {"playlistV2": {}}}

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = expected

    mock_http = MagicMock()
    mock_http.__aenter__ = AsyncMock(return_value=mock_http)
    mock_http.__aexit__ = AsyncMock(return_value=False)
    mock_http.get = AsyncMock(return_value=mock_resp)

    with patch("httpx.AsyncClient", return_value=mock_http):
        result = await client._query("fetchPlaylist", {"uri": "spotify:playlist:abc"})

    assert result == expected


@pytest.mark.asyncio
async def test_query_returns_none_when_no_hash():
    client = SpotifyPartnerClient()
    client._graphql_hashes = {}
    client._access_token = "tok"
    client._access_token_expires = time.time() + 3600
    client._client_token = "ctok"
    client._client_token_expires = time.time() + 3600

    with patch.object(client, "_find_hash_in_js", new_callable=AsyncMock, return_value=""):
        result = await client._query("unknownOp", {})

    assert result is None


@pytest.mark.asyncio
async def test_query_401_clears_token():
    client = SpotifyPartnerClient()
    client._access_token = "expired_tok"
    client._access_token_expires = time.time() + 3600
    client._client_token = "ctok"
    client._client_token_expires = time.time() + 3600

    mock_resp = MagicMock()
    mock_resp.status_code = 401

    mock_http = MagicMock()
    mock_http.__aenter__ = AsyncMock(return_value=mock_http)
    mock_http.__aexit__ = AsyncMock(return_value=False)
    mock_http.get = AsyncMock(return_value=mock_resp)

    with patch("httpx.AsyncClient", return_value=mock_http):
        result = await client._query("fetchPlaylist", {})

    assert result is None
    assert client._access_token == ""
    assert client._access_token_expires == 0


@pytest.mark.asyncio
async def test_query_request_exception_returns_none():
    client = SpotifyPartnerClient()
    client._access_token = "tok"
    client._access_token_expires = time.time() + 3600
    client._client_token = "ctok"
    client._client_token_expires = time.time() + 3600

    mock_http = MagicMock()
    mock_http.__aenter__ = AsyncMock(return_value=mock_http)
    mock_http.__aexit__ = AsyncMock(return_value=False)
    mock_http.get = AsyncMock(side_effect=Exception("Network error"))

    with patch("httpx.AsyncClient", return_value=mock_http):
        result = await client._query("fetchPlaylist", {})

    assert result is None


# ---------------------------------------------------------------------------
# _fmt_track_from_item
# ---------------------------------------------------------------------------


def test_fmt_track_valid():
    client = SpotifyPartnerClient()
    item = {
        "itemV2": {
            "__typename": "TrackResponseWrapper",
            "data": {
                "uri": "spotify:track:abc123",
                "name": "Test Song",
                "artists": {"items": [{"profile": {"name": "Test Artist"}, "uri": "spotify:artist:x1"}]},
                "albumOfTrack": {
                    "name": "Test Album",
                    "coverArt": {"sources": [{"url": "https://img", "width": 300}]},
                },
                "trackDuration": {"totalMilliseconds": 210000},
            },
        }
    }
    result = client._fmt_track_from_item(item)
    assert result is not None
    assert result["id"] == "abc123"
    assert result["title"] == "Test Song"
    assert result["artist"] == "Test Artist"
    assert result["album"] == "Test Album"
    assert result["duration_ms"] == 210000
    assert result["source"] == "spotify"


def test_fmt_track_wrong_typename():
    client = SpotifyPartnerClient()
    item = {"itemV2": {"__typename": "EpisodeResponseWrapper", "data": {}}}
    result = client._fmt_track_from_item(item)
    assert result is None


def test_fmt_track_empty_item():
    client = SpotifyPartnerClient()
    result = client._fmt_track_from_item({})
    assert result is None


def test_fmt_track_no_artists():
    client = SpotifyPartnerClient()
    item = {
        "itemV2": {
            "__typename": "TrackResponseWrapper",
            "data": {
                "uri": "spotify:track:xyz",
                "name": "Solo",
                "artists": {"items": []},
                "albumOfTrack": {"name": "Album"},
                "trackDuration": {"totalMilliseconds": 60000},
            },
        }
    }
    result = client._fmt_track_from_item(item)
    assert result is not None
    assert result["artist"] == "Unknown Artist"
    assert result["artist_id"] is None


# ---------------------------------------------------------------------------
# get_playlist — cache hit
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_playlist_cache_hit():
    client = SpotifyPartnerClient()
    cached_payload = json.dumps({"id": "pl1", "tracks": [], "title": "Cached"})

    with patch("app.core.cache.cache_manager") as mock_cache:
        mock_cache.get = AsyncMock(return_value=cached_payload)
        result = await client.get_playlist("pl1")

    assert result is not None
    assert result["title"] == "Cached"


@pytest.mark.asyncio
async def test_get_playlist_returns_none_on_no_data():
    client = SpotifyPartnerClient()

    with patch("app.core.cache.cache_manager") as mock_cache:
        mock_cache.get = AsyncMock(return_value=None)
        with patch.object(client, "_query", new_callable=AsyncMock, return_value=None):
            result = await client.get_playlist("pl1")

    assert result is None


@pytest.mark.asyncio
async def test_get_playlist_single_page():
    client = SpotifyPartnerClient()

    pl_data = {
        "data": {
            "playlistV2": {
                "name": "My Playlist",
                "images": {"items": [{"sources": [{"url": "https://cover.jpg"}]}]},
                "content": {
                    "totalCount": 2,
                    "items": [
                        {
                            "itemV2": {
                                "__typename": "TrackResponseWrapper",
                                "data": {
                                    "uri": "spotify:track:t1",
                                    "name": "Track 1",
                                    "artists": {"items": [{"profile": {"name": "A"}, "uri": "spotify:artist:a1"}]},
                                    "albumOfTrack": {"name": "Alb"},
                                    "trackDuration": {"totalMilliseconds": 180000},
                                },
                            }
                        },
                        {
                            "itemV2": {
                                "__typename": "TrackResponseWrapper",
                                "data": {
                                    "uri": "spotify:track:t2",
                                    "name": "Track 2",
                                    "artists": {"items": [{"profile": {"name": "B"}, "uri": "spotify:artist:b1"}]},
                                    "albumOfTrack": {"name": "Alb2"},
                                    "trackDuration": {"totalMilliseconds": 200000},
                                },
                            }
                        },
                    ],
                },
            }
        }
    }

    with patch("app.core.cache.cache_manager") as mock_cache:
        mock_cache.get = AsyncMock(return_value=None)
        mock_cache.set = AsyncMock()
        with patch.object(client, "_query", new_callable=AsyncMock, return_value=pl_data):
            result = await client.get_playlist("pl1")

    assert result is not None
    assert result["title"] == "My Playlist"
    assert len(result["tracks"]) == 2
    assert result["tracks"][0]["title"] == "Track 1"
    assert result["image_url"] == "https://cover.jpg"
    mock_cache.set.assert_called_once()


# ---------------------------------------------------------------------------
# invalidate_playlist_cache
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# _paginate_tracks / _first_image_url / _cache_set_playlist
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_paginate_tracks_fetches_remaining_pages():
    client = SpotifyPartnerClient()
    page = {
        "data": {
            "playlistV2": {
                "content": {
                    "items": [
                        {
                            "itemV2": {
                                "__typename": "TrackResponseWrapper",
                                "data": {
                                    "uri": "spotify:track:p1",
                                    "name": "Paged",
                                    "artists": {"items": [{"profile": {"name": "A"}, "uri": "spotify:artist:a"}]},
                                    "albumOfTrack": {"name": "Alb"},
                                    "trackDuration": {"totalMilliseconds": 1000},
                                },
                            }
                        }
                    ]
                }
            }
        }
    }
    with (
        patch("app.services.spotify_partner._jitter", new_callable=AsyncMock),
        patch.object(client, "_query", new_callable=AsyncMock, return_value=page) as mock_q,
    ):
        # batch=1, total=3 → loop runs for offsets 1 and 2
        tracks = await client._paginate_tracks({"uri": "u"}, batch=1, total=3)

    assert len(tracks) == 2
    assert mock_q.await_count == 2


@pytest.mark.asyncio
async def test_paginate_tracks_stops_on_empty_page():
    client = SpotifyPartnerClient()
    with (
        patch("app.services.spotify_partner._jitter", new_callable=AsyncMock),
        patch.object(client, "_query", new_callable=AsyncMock, return_value=None),
    ):
        tracks = await client._paginate_tracks({"uri": "u"}, batch=1, total=5)
    assert tracks == []


def test_first_image_url_none_when_no_images():
    assert SpotifyPartnerClient._first_image_url({}) is None
    assert SpotifyPartnerClient._first_image_url({"images": {"items": []}}) is None


def test_first_image_url_returns_first_source():
    pl = {"images": {"items": [{"sources": [{"url": "https://cover"}]}]}}
    assert SpotifyPartnerClient._first_image_url(pl) == "https://cover"


@pytest.mark.asyncio
async def test_cache_set_playlist_swallows_error():
    client = SpotifyPartnerClient()
    with patch("app.core.cache.cache_manager") as mock_cache:
        mock_cache.set = AsyncMock(side_effect=Exception("Redis down"))
        # Must not raise
        await client._cache_set_playlist("sp:pl:x", {"id": "x"})


@pytest.mark.asyncio
async def test_invalidate_playlist_cache():
    client = SpotifyPartnerClient()
    with patch("app.core.cache.cache_manager") as mock_cache:
        mock_cache.delete = AsyncMock()
        await client.invalidate_playlist_cache("pl1")
    mock_cache.delete.assert_called_once_with("sp:pl:pl1")


@pytest.mark.asyncio
async def test_invalidate_playlist_cache_swallows_error():
    client = SpotifyPartnerClient()
    with patch("app.core.cache.cache_manager") as mock_cache:
        mock_cache.delete = AsyncMock(side_effect=Exception("Redis down"))
        # Should not raise
        await client.invalidate_playlist_cache("pl1")


# ---------------------------------------------------------------------------
# search_tracks — text search via web-player GraphQL (discussion #132)
# ---------------------------------------------------------------------------


def _search_response(items: list[dict]) -> dict:
    return {"data": {"searchV2": {"tracksV2": {"items": items}}}}


def _track_item(wrapper_key: str = "item") -> dict:
    return {
        wrapper_key: {
            "__typename": "TrackResponseWrapper",
            "data": {
                "uri": "spotify:track:abc123",
                "name": "Primo Victoria",
                "artists": {"items": [{"uri": "spotify:artist:art1", "profile": {"name": "Sabaton"}}]},
                "albumOfTrack": {
                    "name": "Primo Victoria",
                    "coverArt": {"sources": [{"url": "https://img", "width": 300}]},
                },
                "trackDuration": {"totalMilliseconds": 250000},
            },
        }
    }


@pytest.mark.asyncio
async def test_search_tracks_returns_formatted_tracks():
    client = SpotifyPartnerClient()
    with patch.object(client, "_query", new_callable=AsyncMock) as mock_query:
        mock_query.return_value = _search_response([_track_item()])
        results = await client.search_tracks("sabaton", limit=10)

    assert len(results) == 1
    track = results[0]
    assert track["id"] == "abc123"
    assert track["title"] == "Primo Victoria"
    assert track["artist"] == "Sabaton"
    assert track["source"] == "spotify"

    operation, variables = mock_query.call_args[0]
    assert operation == "searchTracks"
    assert variables["searchTerm"] == "sabaton"


@pytest.mark.asyncio
async def test_search_tracks_accepts_itemv2_wrapper():
    """Playlist responses use itemV2; search uses item — both must parse."""
    client = SpotifyPartnerClient()
    with patch.object(client, "_query", new_callable=AsyncMock) as mock_query:
        mock_query.return_value = _search_response([_track_item("itemV2")])
        results = await client.search_tracks("sabaton")

    assert len(results) == 1


@pytest.mark.asyncio
async def test_search_tracks_empty_on_query_failure():
    client = SpotifyPartnerClient()
    with patch.object(client, "_query", new_callable=AsyncMock) as mock_query:
        mock_query.return_value = None
        assert await client.search_tracks("sabaton") == []


@pytest.mark.asyncio
async def test_search_tracks_skips_non_track_items():
    client = SpotifyPartnerClient()
    bad = {"item": {"__typename": "EpisodeResponseWrapper", "data": {"uri": "spotify:episode:x"}}}
    with patch.object(client, "_query", new_callable=AsyncMock) as mock_query:
        mock_query.return_value = _search_response([bad, _track_item()])
        results = await client.search_tracks("sabaton")

    assert len(results) == 1
    assert results[0]["id"] == "abc123"


def test_lazy_chunk_urls_resolves_search_chunk():
    js = (
        'd.u=e=>""+(({4406:"xpui-routes-search",1872:"xpui-routes-playlist"})[e]||e)'
        '+"."+({4406:"baf6d82e",1872:"deadbeef"})[e]+".js"'
    )
    urls = SpotifyPartnerClient._lazy_chunk_urls(js, "searchTracks")
    assert urls == ["https://open.spotifycdn.com/cdn/build/web-player/xpui-routes-search.baf6d82e.js"]


def test_lazy_chunk_urls_no_webpack_map():
    assert SpotifyPartnerClient._lazy_chunk_urls("var x = 1;", "searchTracks") == []


@pytest.mark.asyncio
async def test_scan_js_urls_picks_operations_own_hash():
    """Greedy matching must not capture the next operation's hash in the window."""
    js = '"searchTracks","query","' + "a" * 64 + '",null);new E.l("searchUsers","query","' + "b" * 64 + '",null)'
    client = SpotifyPartnerClient()
    resp = MagicMock(text=js)
    http = MagicMock()
    http.get = AsyncMock(return_value=resp)
    found, _ = await client._scan_js_urls(http, ["https://js"], "searchTracks", collect_lazy=False)
    assert found == "a" * 64


@pytest.mark.asyncio
async def test_get_playlist_truncated_result_not_cached():
    """A page fetch that fails mid-pagination must not poison the cache."""

    client = SpotifyPartnerClient()
    item = {
        "itemV2": {
            "__typename": "TrackResponseWrapper",
            "data": {
                "uri": "spotify:track:t1",
                "name": "T",
                "artists": {"items": [{"profile": {"name": "A"}, "uri": "spotify:artist:a1"}]},
                "albumOfTrack": {"name": "Alb"},
                "trackDuration": {"totalMilliseconds": 1000},
            },
        }
    }
    first = {"data": {"playlistV2": {"name": "P", "content": {"totalCount": 999, "items": [item]}}}}

    with patch("app.core.cache.cache_manager") as mock_cache:
        mock_cache.get = AsyncMock(return_value=None)
        mock_cache.set = AsyncMock()
        with patch.object(client, "_query", new_callable=AsyncMock, side_effect=[first, None]):
            result = await client.get_playlist("pl1")
        assert result is not None
        mock_cache.set.assert_not_called()


def test_playlist_cache_ttl_shorter_than_watchlist_interval():
    from app.services import spotify_partner

    assert spotify_partner._CACHE_TTL_PLAYLIST < 60 * 60


# ---------------------------------------------------------------------------
# TOTP secret source outage
# ---------------------------------------------------------------------------


def _http_returning(resp: MagicMock | httpx.Response) -> MagicMock:
    http = MagicMock()
    http.__aenter__ = AsyncMock(return_value=http)
    http.__aexit__ = AsyncMock(return_value=False)
    http.get = AsyncMock(return_value=resp)
    return http


def _http_404() -> MagicMock:
    request = httpx.Request("GET", "https://secrets.example/secretDict.json")
    return _http_returning(httpx.Response(404, request=request))


@pytest.mark.asyncio
async def test_totp_source_down_uses_builtin_secret():
    client = SpotifyPartnerClient()
    with patch("httpx.AsyncClient", return_value=_http_404()):
        await client._refresh_totp_secret()

    assert client._totp_version == "61"
    assert len(_totp(client._totp_secret)) == 6
    assert client._totp_secret_expires > time.time()


@pytest.mark.asyncio
async def test_totp_source_down_keeps_last_good_secret():
    client = SpotifyPartnerClient()
    client._totp_secret = "GEZDGNBV"  # noqa: S105
    client._totp_version = "99"
    with patch("httpx.AsyncClient", return_value=_http_404()):
        await client._refresh_totp_secret()

    assert client._totp_secret == "GEZDGNBV"  # noqa: S105
    assert client._totp_version == "99"
    assert client._totp_secret_expires > time.time()


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", [{}, [], {"latest": [1]}, {"62": "abc"}])
async def test_totp_source_malformed_uses_builtin_secret(payload):
    client = SpotifyPartnerClient()
    resp = MagicMock()
    resp.json.return_value = payload
    with patch("httpx.AsyncClient", return_value=_http_returning(resp)):
        await client._refresh_totp_secret()

    assert client._totp_version == "61"


# ---------------------------------------------------------------------------
# Private playlists — NotFound for the anonymous session, retried with sp_dc
# ---------------------------------------------------------------------------

_NOT_FOUND = {"data": {"playlistV2": {"__typename": "NotFound", "message": "not found"}}}
_PRIVATE = {"data": {"playlistV2": {"__typename": "Playlist", "name": "Private", "content": {"totalCount": 0}}}}


def _query_by_session(account_response: dict | Exception):
    """Fake _query: anonymous sessions get NotFound, sp_dc sessions get account_response."""

    async def fake(self, operation, variables, _retry=True):
        if not self._sp_dc:
            return _NOT_FOUND
        if isinstance(account_response, Exception):
            raise account_response
        return account_response

    return fake


async def _get_playlist(sp_dc: str | None, account_response: dict | Exception) -> dict | None:
    with (
        patch("app.core.cache.cache_manager") as cache,
        patch("app.services.spotify_partner.settings") as settings,
        patch.object(SpotifyPartnerClient, "_query", _query_by_session(account_response)),
    ):
        cache.get = AsyncMock(return_value=None)
        cache.set = AsyncMock()
        settings.SPOTIFY_SP_DC = sp_dc
        return await SpotifyPartnerClient().get_playlist("pl1")


@pytest.mark.asyncio
async def test_get_playlist_not_found_without_sp_dc_returns_none():
    assert await _get_playlist(None, _PRIVATE) is None


@pytest.mark.asyncio
async def test_get_playlist_not_found_retries_with_sp_dc():
    result = await _get_playlist("cookie", _PRIVATE)
    assert result is not None
    assert result["title"] == "Private"


@pytest.mark.asyncio
async def test_get_playlist_not_found_for_account_returns_none():
    assert await _get_playlist("cookie", _NOT_FOUND) is None


@pytest.mark.asyncio
async def test_get_playlist_rejected_sp_dc_returns_none():
    """A bad cookie must not stop the later fallbacks in SpotifyService."""
    assert await _get_playlist("cookie", httpx.ConnectError("boom")) is None


@pytest.mark.asyncio
@pytest.mark.parametrize(("sp_dc", "expected"), [(None, None), ("cookie", "sp_dc=cookie")])
async def test_access_token_request_sends_cookie_only_for_account_session(sp_dc, expected):
    client = SpotifyPartnerClient(sp_dc=sp_dc)
    client._totp_secret = "GEZDGNBV"  # noqa: S105
    client._totp_secret_expires = time.time() + 3600
    resp = MagicMock()
    resp.json.return_value = {"accessToken": "tok"}
    with patch("httpx.AsyncClient", return_value=_http_returning(resp)) as http_cls:
        await client._refresh_access_token()

    assert http_cls.call_args.kwargs["headers"].get("Cookie") == expected
