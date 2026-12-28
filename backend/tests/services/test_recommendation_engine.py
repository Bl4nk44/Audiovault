from datetime import datetime
from typing import cast
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.schemas.recommendation import RecommendationResponse, RecommendedTrack
from app.services.listening.base import ListeningError, ProviderCredentials
from app.services.listening.lastfm import LastfmProvider
from app.services.listening.listenbrainz import ListenBrainzProvider
from app.services.recommendation_engine import HybridRecommendationEngine

NO_DB = cast(AsyncSession, None)  # db is unused on the paths under test
LB_CREDS = ProviderCredentials(provider="listenbrainz", username="lb", secret="tok")
LASTFM_CREDS = ProviderCredentials(provider="lastfm", username="lf", secret="sk")


def _deezer_track(track_id, title, artist):
    return {"id": track_id, "title": title, "artist": artist, "image_url": f"https://img/{track_id}"}


@pytest.fixture
def cache():
    cache = AsyncMock()
    cache.get.return_value = None
    with patch("app.services.recommendation_engine.cache_manager", cache):
        yield cache


@pytest.fixture(autouse=True)
def deezer():
    """Deezer that knows one artist and suggests one new track and one new artist."""
    deezer = AsyncMock()
    deezer.search_artists.return_value = [{"id": "1", "name": "Artist"}]
    deezer.get_artist_radio.return_value = [
        _deezer_track("10", "Song", "Artist"),  # already in the listening history
        _deezer_track("11", "New Song", "Other"),
    ]
    deezer.get_related_artists.return_value = [
        {"id": "1", "name": "Artist", "image_url": None},  # a seed, not a discovery
        {"id": "2", "name": "Other", "image_url": "https://img/a"},
    ]
    deezer.search_playlists.return_value = []
    with patch("app.services.recommendation_engine.DeezerService", return_value=deezer):
        yield deezer


@pytest.fixture
def provider():
    p = AsyncMock()
    p.name = "listenbrainz"
    p.get_seeds.return_value = ([("Song", "Artist")], ["Artist"])
    return p


@pytest.fixture
def engine(provider, cache):
    return HybridRecommendationEngine(provider=provider, credentials=LB_CREDS)


@pytest.fixture
def user():
    return User(id=uuid4(), username="testuser")


@pytest.mark.asyncio
async def test_cache_hit_short_circuits(engine, user, cache, provider):
    cached = RecommendationResponse(
        tracks=[RecommendedTrack(name="Cached", artist="Artist", url="", match=1.0)],
        source="cache",
        cache_status="hit",
        provider="listenbrainz",
        generated_at=datetime.now(),
    )
    cache.get.return_value = cached.model_dump_json()

    result = await engine.get_recommendations(user)

    assert result.tracks[0].name == "Cached"
    provider.get_seeds.assert_not_called()


@pytest.mark.asyncio
async def test_deezer_expands_listening_history(engine, user, cache):
    result = await engine.get_recommendations(user)

    assert [(t.name, t.artist, t.url) for t in result.tracks] == [
        ("New Song", "Other", "https://www.deezer.com/track/11")
    ]
    assert [a.name for a in result.artists] == ["Other"]
    assert result.provider == "listenbrainz"
    assert result.source == "listenbrainz+deezer"
    cache.set.assert_called_once()


@pytest.mark.asyncio
async def test_force_refresh_bypasses_cache(engine, user, cache, provider):
    cache.get.return_value = "should be ignored"

    await engine.get_recommendations(user, force_refresh=True)

    cache.get.assert_not_called()
    provider.get_seeds.assert_awaited_once_with(LB_CREDS, variety=True)


@pytest.mark.asyncio
async def test_deezer_failure_degrades_to_empty(engine, user, deezer, cache):
    deezer.search_artists.side_effect = OSError("offline")
    deezer.search_playlists.side_effect = OSError("offline")

    result = await engine.get_recommendations(user)

    assert (result.tracks, result.artists, result.playlists) == ([], [], [])
    assert result.source == "unknown"
    cache.set.assert_not_called()


@pytest.mark.asyncio
async def test_provider_failure_degrades_to_empty(engine, user, provider, cache):
    provider.get_seeds.side_effect = ListeningError("provider down")

    result = await engine.get_recommendations(user)

    assert result.tracks == []
    cache.set.assert_not_called()


@pytest.mark.asyncio
async def test_artist_seeds_come_from_tracks_and_joined_names_are_split(engine, user, provider, deezer):
    """ListenBrainz answers 204 for stats of new accounts, so only recent listens exist."""
    provider.get_seeds.return_value = ([("JUNGS", "Sido, Gzuz")], [])
    deezer.search_artists.side_effect = lambda name, limit: [{"id": "7", "name": "Sido"}] if name == "Sido" else []

    result = await engine.get_recommendations(user)

    assert [t.name for t in result.tracks] == ["Song", "New Song"]
    deezer.get_artist_radio.assert_awaited_once_with("7")
    deezer.search_playlists.assert_awaited_once_with("Sido, Gzuz", limit=3)


@pytest.mark.asyncio
async def test_playlists_are_deduplicated(engine, user, provider, deezer):
    provider.get_seeds.return_value = ([], ["Nirvana", "Foo Fighters"])
    deezer.search_playlists.return_value = [{"id": "p1", "title": "Grunge", "image_url": "img", "track_count": 20}]

    result = await engine.get_recommendations(user)

    assert [(p.id, p.title) for p in result.playlists] == [("p1", "Grunge")]


@pytest.mark.asyncio
async def test_cache_write_failure_does_not_lose_results(engine, user, cache):
    cache.set.side_effect = RuntimeError("redis down")

    result = await engine.get_recommendations(user)

    assert len(result.tracks) == 1


@pytest.mark.asyncio
async def test_not_connected_yields_empty(cache, user):
    result = await HybridRecommendationEngine().get_recommendations(user)

    assert result.provider == "none"
    assert result.source == "unknown"


# --- for_user provider selection ---


async def _engine_for(user, connected):
    with patch(
        "app.services.recommendation_engine.connected_providers", new_callable=AsyncMock, return_value=connected
    ):
        return await HybridRecommendationEngine.for_user(user, db=NO_DB)


@pytest.mark.asyncio
async def test_for_user_picks_listenbrainz_even_when_lastfm_was_preferred(user):
    user.preferences = {"listening_provider": "lastfm"}  # saved by an older version
    lbz = ListenBrainzProvider(service=AsyncMock())

    engine = await _engine_for(user, [(LastfmProvider(service=AsyncMock()), LASTFM_CREDS), (lbz, LB_CREDS)])

    assert engine.provider is lbz
    assert engine.credentials is LB_CREDS


@pytest.mark.asyncio
async def test_for_user_ignores_lastfm_as_a_source(user):
    engine = await _engine_for(user, [(LastfmProvider(service=AsyncMock()), LASTFM_CREDS)])

    assert engine.is_connected is False
