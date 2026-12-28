from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.deezer_service import DeezerService

# Deezer returns HTTP 200 with this body when the rate-limit quota is hit
DEEZER_QUOTA_ERROR = {"error": {"type": "Exception", "message": "Quota limit exceeded", "code": 4}, "data": []}


def _cm(json_payload, status: int = 200):
    """Build an async-context-manager mock for aiohttp ClientSession.get."""
    resp = MagicMock()
    resp.status = status
    resp.json = AsyncMock(return_value=json_payload)
    return MagicMock(__aenter__=AsyncMock(return_value=resp))


@pytest.fixture
def deezer_service():
    return DeezerService()


@pytest.mark.asyncio
async def test_deezer_search_basic(deezer_service):
    mock_response_data = {
        "data": [
            {
                "id": 123,
                "title": "Song Title",
                "artist": {"name": "Artist Name"},
                "album": {"title": "Album Title", "cover_medium": "http://img.url"},
                "duration": 180,
                "rank": 1000,
                "isrc": "ISRC123",
            }
        ]
    }

    with patch("aiohttp.ClientSession.get") as mock_get:
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(return_value=mock_response_data)

        mock_get.return_value.__aenter__.return_value = mock_response

        results = await deezer_service.search("test query")

        assert len(results) == 1
        assert results[0]["title"] == "Song Title"
        assert results[0]["artist"] == "Artist Name"
        assert results[0]["duration_ms"] == 180000


@pytest.mark.asyncio
async def test_deezer_search_track_url(deezer_service):
    mock_track_data = {
        "id": 123,
        "title": "Song Title",
        "artist": {"name": "Artist Name"},
        "album": {"title": "Album Title", "cover_medium": "http://img.url"},
        "duration": 180,
    }

    with patch("aiohttp.ClientSession.get") as mock_get:
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(return_value=mock_track_data)
        mock_get.return_value.__aenter__.return_value = mock_response

        results = await deezer_service.search("https://www.deezer.com/track/123")

        assert len(results) == 1
        assert results[0]["id"] == "123"


@pytest.mark.asyncio
async def test_deezer_get_playlist_details(deezer_service):
    mock_pl_data = {
        "id": 456,
        "title": "My Playlist",
        "description": "Desc",
        "picture_medium": "http://pl.img",
        "creator": {"name": "Author"},
        "tracks": {
            "data": [
                {"id": 123, "title": "Song", "artist": {"name": "Artist"}, "album": {"title": "Album"}, "duration": 100}
            ]
        },
    }

    with patch("aiohttp.ClientSession.get") as mock_get:
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(return_value=mock_pl_data)
        mock_get.return_value.__aenter__.return_value = mock_response

        details = await deezer_service.get_playlist_details("456")

        assert details["title"] == "My Playlist"
        assert len(details["tracks"]) == 1


@pytest.mark.asyncio
async def test_deezer_get_artist_details(deezer_service):
    mock_responses = [
        {"id": 789, "name": "Mega Artist", "picture_medium": "http://art.img"},  # artist
        {
            "data": [
                {"id": 1, "title": "Top 1", "artist": {"name": "Mega Artist"}, "album": {"title": "A"}, "duration": 60}
            ]
        },  # top tracks
        {
            "data": [{"id": 10, "title": "Album 1", "cover_medium": "http://cov.img", "release_date": "2024-01-01"}]
        },  # albums
    ]

    with patch("aiohttp.ClientSession.get") as mock_get:
        # Create separate mock responses for each call
        m1 = MagicMock()
        m1.status = 200
        m1.json = AsyncMock(return_value=mock_responses[0])

        m2 = MagicMock()
        m2.status = 200
        m2.json = AsyncMock(return_value=mock_responses[1])

        m3 = MagicMock()
        m3.status = 200
        m3.json = AsyncMock(return_value=mock_responses[2])

        # mock_get.return_value is a CM. Its __aenter__.return_value is what 'async with' gets.
        # We need each call to 'get' to return a NEW MagicMock that behaves as a CM.
        mock_get.side_effect = [
            MagicMock(__aenter__=AsyncMock(return_value=m1)),
            MagicMock(__aenter__=AsyncMock(return_value=m2)),
            MagicMock(__aenter__=AsyncMock(return_value=m3)),
        ]

        details = await deezer_service.get_artist_details("789")

        assert details["name"] == "Mega Artist"
        assert len(details["tracks"]) == 1
        assert len(details["albums"]) == 1


@pytest.mark.asyncio
async def test_search_playlists_retries_on_quota_error(deezer_service):
    """Deezer quota error (HTTP 200 + code 4) must trigger a retry, not a silent empty list."""
    ok = {
        "data": [{"id": 99, "title": "Paluch Mix", "nb_tracks": 25, "link": "http://x", "picture_medium": "http://i"}]
    }

    with patch("asyncio.sleep", new=AsyncMock()), patch("aiohttp.ClientSession.get") as mock_get:
        mock_get.side_effect = [_cm(DEEZER_QUOTA_ERROR), _cm(ok)]

        results = await deezer_service.search_playlists("Paluch")

        assert mock_get.call_count == 2  # retried after the quota error
        assert len(results) == 1
        assert results[0]["id"] == "99"
        assert results[0]["type"] == "playlist"
        assert results[0]["track_count"] == 25
        assert results[0]["tracks_count"] == 25


@pytest.mark.asyncio
async def test_search_playlists_quota_never_clears_returns_empty(deezer_service):
    """If quota stays exhausted across all retries, return [] cleanly (no crash)."""
    with patch("asyncio.sleep", new=AsyncMock()), patch("aiohttp.ClientSession.get") as mock_get:
        mock_get.side_effect = [_cm(DEEZER_QUOTA_ERROR) for _ in range(10)]

        results = await deezer_service.search_playlists("Paluch")

        assert results == []
        assert mock_get.call_count >= 2  # attempted retries before giving up


@pytest.mark.asyncio
async def test_search_retries_on_quota_error(deezer_service):
    """Track search must also recover from a transient quota error."""
    ok = {
        "data": [
            {
                "id": 5,
                "title": "Song",
                "artist": {"name": "A"},
                "album": {"title": "Alb", "cover_medium": "http://c"},
                "duration": 100,
            }
        ]
    }

    with patch("asyncio.sleep", new=AsyncMock()), patch("aiohttp.ClientSession.get") as mock_get:
        mock_get.side_effect = [_cm(DEEZER_QUOTA_ERROR), _cm(ok)]

        results = await deezer_service.search("query")

        assert mock_get.call_count == 2
        assert len(results) == 1
        assert results[0]["id"] == "5"


@pytest.mark.asyncio
async def test_related_artists_and_radio():
    service = DeezerService()
    responses = {
        "/artist/1/related": {"data": [{"id": 2, "name": "Blur", "picture_medium": "https://img/b"}]},
        "/artist/1/radio": {
            "data": [{"id": 3, "title": "Song 2", "duration": 120, "artist": {"name": "Blur"}, "album": {}}]
        },
    }

    async def fetch(path, params=None):
        return responses.get(path)

    with patch.object(service, "_fetch", side_effect=fetch):
        assert [a["name"] for a in await service.get_related_artists("1")] == ["Blur"]
        assert [(t["id"], t["artist"]) for t in await service.get_artist_radio("1")] == [("3", "Blur")]
        assert await service.get_related_artists("9") == []
        assert await service.get_artist_radio("9") == []
