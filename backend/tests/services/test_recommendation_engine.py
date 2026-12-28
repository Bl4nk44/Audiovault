from datetime import datetime
from typing import cast
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.schemas.recommendation import RecommendationResponse, RecommendedTrack
from app.services.lastfm_service import LastfmError
from app.services.listening.base import ProviderCredentials
from app.services.recommendation_engine import HybridRecommendationEngine

NO_DB = cast(AsyncSession, None)  # db is unused on the paths under test


def _fake_provider(name="lastfm"):
    p = AsyncMock()
    p.name = name
    p.get_seeds = AsyncMock(return_value=([("Song", "Artist")], ["Artist"]))
    p.get_recommended_artists = AsyncMock(return_value=[])
    return p


@pytest.fixture
def mock_expansion():
    exp = AsyncMock()
    exp.recommend_from_seeds = AsyncMock(return_value=[])
    return exp


@pytest.fixture
def mock_cache_manager():
    cache = AsyncMock()
    cache.get.return_value = None
    return cache


@pytest.fixture(autouse=True)
def _no_network_deezer():
    """Keep the Deezer image / playlist back-fill offline in engine tests."""
    deezer = AsyncMock()
    deezer.search.return_value = []
    deezer.search_playlists.return_value = []
    deezer.search_artists.return_value = []
    with patch("app.services.recommendation_engine.DeezerService", return_value=deezer):
        yield deezer


@pytest.fixture
def provider():
    return _fake_provider()


@pytest.fixture
def engine(provider, mock_expansion, mock_cache_manager):
    with patch("app.services.recommendation_engine.cache_manager", mock_cache_manager):
        return HybridRecommendationEngine(
            provider=provider,
            credentials=ProviderCredentials(provider="lastfm", username="lfuser", secret="sk"),
            expansion=mock_expansion,
        )


@pytest.fixture
def user():
    return User(id=uuid4(), username="testuser")


@pytest.mark.asyncio
async def test_cache_hit_short_circuits(engine, user, mock_cache_manager, mock_expansion):
    cached = RecommendationResponse(
        tracks=[RecommendedTrack(name="Cached", artist="Artist", url="", match=1.0)],
        source="cache",
        cache_status="hit",
        provider="lastfm",
        generated_at=datetime.now(),
    )
    mock_cache_manager.get.return_value = cached.model_dump_json()

    result = await engine.get_recommendations(user)

    assert result.source == "cache"
    assert result.tracks[0].name == "Cached"
    mock_expansion.recommend_from_seeds.assert_not_called()


@pytest.mark.asyncio
async def test_expands_seeds_into_tracks(engine, user, mock_expansion):
    mock_expansion.recommend_from_seeds.return_value = [
        RecommendedTrack(name="Rec", artist="Artist", url="", match=0.9)
    ]

    result = await engine.get_recommendations(user)

    assert result.source == "lastfm+deezer"
    assert result.provider == "lastfm"
    assert result.lastfm_connected is True
    assert len(result.tracks) == 1
    engine.cache.set.assert_called_once()


@pytest.mark.asyncio
async def test_expansion_failure_degrades_to_unknown(engine, user, mock_expansion):
    mock_expansion.recommend_from_seeds.side_effect = LastfmError("boom")

    result = await engine.get_recommendations(user)

    assert result.source == "unknown"
    assert result.tracks == []


@pytest.mark.asyncio
async def test_not_connected_yields_empty(mock_cache_manager):
    with patch("app.services.recommendation_engine.cache_manager", mock_cache_manager):
        engine = HybridRecommendationEngine(provider=None, credentials=None)
    user = User(id=uuid4(), username="u")

    result = await engine.get_recommendations(user)

    assert result.provider == "none"
    assert result.source == "unknown"
    assert result.lastfm_connected is False


@pytest.mark.asyncio
async def test_force_refresh_bypasses_cache(engine, user, mock_cache_manager, mock_expansion):
    mock_cache_manager.get.return_value = "should be ignored"
    mock_expansion.recommend_from_seeds.return_value = []

    await engine.get_recommendations(user, force_refresh=True)

    mock_cache_manager.get.assert_not_called()
    mock_expansion.recommend_from_seeds.assert_called_once()


@pytest.mark.asyncio
async def test_provider_field_reflects_listenbrainz(mock_expansion, mock_cache_manager):
    with patch("app.services.recommendation_engine.cache_manager", mock_cache_manager):
        engine = HybridRecommendationEngine(
            provider=_fake_provider("listenbrainz"),
            credentials=ProviderCredentials(provider="listenbrainz", username="lb", secret="tok"),
            expansion=mock_expansion,
        )
    mock_expansion.recommend_from_seeds.return_value = [RecommendedTrack(name="T", artist="A", url="", match=1.0)]

    result = await engine.get_recommendations(User(id=uuid4(), username="u"))

    assert result.provider == "listenbrainz"
    assert result.lastfm_connected is False


# --- for_user provider selection ---


@pytest.mark.asyncio
async def test_for_user_auto_picks_first_connected():
    prov = _fake_provider("listenbrainz")
    creds = ProviderCredentials(provider="listenbrainz", username="lb", secret="t")
    user = User(id=uuid4(), username="u")
    user.preferences = {}

    with patch(
        "app.services.recommendation_engine.connected_providers",
        new_callable=AsyncMock,
        return_value=[(prov, creds)],
    ):
        engine = await HybridRecommendationEngine.for_user(user, db=NO_DB)

    assert engine.provider is prov
    assert engine.credentials is creds


@pytest.mark.asyncio
async def test_for_user_honours_preference():
    lfm = _fake_provider("lastfm")
    lbz = _fake_provider("listenbrainz")
    lfm_creds = ProviderCredentials(provider="lastfm", username="lf", secret="s")
    lbz_creds = ProviderCredentials(provider="listenbrainz", username="lb", secret="t")
    user = User(id=uuid4(), username="u")
    user.preferences = {"listening_provider": "listenbrainz"}

    with (
        patch(
            "app.services.recommendation_engine.connected_providers",
            new_callable=AsyncMock,
            return_value=[(lfm, lfm_creds), (lbz, lbz_creds)],
        ),
        patch(
            "app.services.recommendation_engine.get_provider", side_effect=lambda n: lbz if n == "listenbrainz" else lfm
        ),
    ):
        engine = await HybridRecommendationEngine.for_user(user, db=NO_DB)

    assert engine.provider is lbz


@pytest.mark.asyncio
async def test_for_user_nothing_connected_gives_disconnected_engine():
    user = User(id=uuid4(), username="u")
    user.preferences = {}
    with patch(
        "app.services.recommendation_engine.connected_providers",
        new_callable=AsyncMock,
        return_value=[],
    ):
        engine = await HybridRecommendationEngine.for_user(user, db=NO_DB)

    assert engine.is_connected is False


# --- working without the Last.fm similarity graph ---


def _deezer_track(track_id, title, artist):
    return {"id": track_id, "title": title, "artist": artist, "image_url": f"https://img/{track_id}"}


@pytest.mark.asyncio
async def test_deezer_fills_tracks_and_artists_when_lastfm_gives_nothing(engine, user, _no_network_deezer):
    deezer = _no_network_deezer
    deezer.search_artists.return_value = [{"id": "1", "name": "Artist"}]
    deezer.get_artist_radio.return_value = [
        _deezer_track("10", "Song", "Artist"),  # already in the listening history
        _deezer_track("11", "New Song", "Other"),
    ]
    deezer.get_related_artists.return_value = [
        {"id": "1", "name": "Artist", "image_url": None},  # a seed, not a discovery
        {"id": "2", "name": "Other", "image_url": "https://img/a"},
    ]

    result = await engine.get_recommendations(user)

    assert [(t.name, t.artist, t.url) for t in result.tracks] == [
        ("New Song", "Other", "https://www.deezer.com/track/11")
    ]
    assert [a.name for a in result.artists] == ["Other"]
    engine.cache.set.assert_called_once()


@pytest.mark.asyncio
async def test_deezer_failure_degrades_to_empty(engine, user, _no_network_deezer):
    _no_network_deezer.search_artists.side_effect = OSError("offline")

    result = await engine.get_recommendations(user)

    assert result.tracks == []
    assert result.artists == []


@pytest.mark.asyncio
async def test_artist_seeds_come_from_tracks_and_joined_names_are_split(engine, user, provider, _no_network_deezer):
    """ListenBrainz answers 204 for stats of new accounts, so only recent listens exist."""
    provider.get_seeds.return_value = ([("JUNGS", "Sido, Gzuz")], [])
    deezer = _no_network_deezer
    deezer.search_artists.side_effect = lambda name, limit: [{"id": "7", "name": "Sido"}] if name == "Sido" else []
    deezer.get_artist_radio.return_value = [_deezer_track("11", "New Song", "Other")]
    deezer.get_related_artists.return_value = []

    result = await engine.get_recommendations(user)

    assert [t.name for t in result.tracks] == ["New Song"]
    deezer.get_artist_radio.assert_awaited_once_with("7")
    deezer.search_playlists.assert_awaited_once_with("Sido, Gzuz", limit=3)


@pytest.mark.asyncio
async def test_seeds_fall_back_to_the_other_connected_provider(mock_expansion, mock_cache_manager):
    lfm, lbz = _fake_provider("lastfm"), _fake_provider("listenbrainz")
    lfm.get_seeds.return_value = ([], [])
    connected = [
        (lfm, ProviderCredentials(provider="lastfm", username="lf", secret="s")),
        (lbz, ProviderCredentials(provider="listenbrainz", username="lb", secret="t")),
    ]
    user = User(id=uuid4(), username="u")
    user.preferences = {}
    mock_expansion.recommend_from_seeds.return_value = [RecommendedTrack(name="T", artist="A", url="", match=1.0)]
    with (
        patch("app.services.recommendation_engine.cache_manager", mock_cache_manager),
        patch(
            "app.services.recommendation_engine.connected_providers",
            new_callable=AsyncMock,
            return_value=connected,
        ),
    ):
        engine = await HybridRecommendationEngine.for_user(user, db=NO_DB)
    engine.expansion = mock_expansion

    result = await engine.get_recommendations(user)

    assert result.provider == "listenbrainz"
    assert result.source == "listenbrainz+deezer"
    assert len(result.tracks) == 1
