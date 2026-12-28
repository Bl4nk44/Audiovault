import asyncio
import json
import logging
import random
from collections import Counter
from datetime import datetime
from itertools import chain, zip_longest
from typing import TYPE_CHECKING, Any

from app.core.cache import cache_manager
from app.models.user import User
from app.schemas.recommendation import RecommendationResponse, RecommendedArtist, RecommendedPlaylist, RecommendedTrack
from app.services.deezer_service import DeezerService
from app.services.listening.base import ListeningError, ListeningProvider, ProviderCredentials
from app.services.listening.registry import connected_providers
from app.utils.log_sanitize import sanitize_log

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class HybridRecommendationEngine:
    """Generates recommendations from a user's listening history.

    Seeds come from the connected provider whose history can be read
    (ListenBrainz); Deezer's public API expands them into similar music.
    """

    def __init__(
        self,
        provider: ListeningProvider | None = None,
        credentials: ProviderCredentials | None = None,
    ) -> None:
        self.provider = provider
        self.credentials = credentials
        self.cache = cache_manager

    @classmethod
    async def for_user(cls, user: User, db: AsyncSession) -> HybridRecommendationEngine:
        """Build an engine bound to the first connected provider with readable history."""
        for provider, credentials in await connected_providers(user, db):
            if provider.supports_recommendations:
                return cls(provider=provider, credentials=credentials)
        return cls()

    @property
    def is_connected(self) -> bool:
        return self.provider is not None and self.credentials is not None

    async def _get_cached_recommendations(self, cache_key: str) -> RecommendationResponse | None:
        cached_data = await self.cache.get(cache_key)
        if not cached_data:
            return None
        try:
            return RecommendationResponse(**json.loads(cached_data))
        except Exception as e:
            logger.error(f"Failed to parse cached recommendations: {e}")
            return None

    async def _gather_seeds(self, variety: bool) -> tuple[list[tuple[str, str]], list[str]]:
        if self.provider is None or self.credentials is None:
            return [], []
        try:
            seed_tracks, seed_artists = await self.provider.get_seeds(self.credentials, variety=variety)
        except ListeningError as e:
            logger.warning("Seed fetch failed (%s): %s", self.provider.name, e)
            return [], []
        # ListenBrainz has no artist stats for new accounts, only recent listens
        return seed_tracks, seed_artists or list(dict.fromkeys(artist for _, artist in seed_tracks))

    async def _deezer_similar(self, deezer: DeezerService, artist_name: str) -> tuple[list, list]:
        """Radio tracks and related artists for one seed artist."""
        try:
            found = await deezer.search_artists(artist_name, limit=1)
            if not found and "," in artist_name:
                # Scrobbles often join collaborators: "Sido, Gzuz, Estikay"
                found = await deezer.search_artists(artist_name.split(",")[0].strip(), limit=1)
            if not found:
                return [], []
            artist_id = found[0]["id"]
            return await deezer.get_artist_radio(artist_id), await deezer.get_related_artists(artist_id)
        except Exception as e:
            logger.warning("Deezer similarity failed for %s: %s", sanitize_log(artist_name), sanitize_log(e))
            return [], []

    async def _recommend_from_deezer(
        self, seed_tracks: list[tuple[str, str]], seed_artists: list[str], variety: bool
    ) -> tuple[list[RecommendedTrack], list[RecommendedArtist]]:
        """Similar tracks and artists from Deezer's public API, which needs no key."""
        seeds = random.sample(seed_artists, len(seed_artists)) if variety else seed_artists
        deezer = DeezerService()
        similar = await asyncio.gather(*[self._deezer_similar(deezer, name) for name in seeds[:10]])

        known_tracks = {(name.lower(), artist.lower()) for name, artist in seed_tracks}
        known_artists = {name.lower() for name in seed_artists}

        def ranked(batches: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
            # Most often suggested first; ties alternate between seeds so one artist cannot fill the page
            items = [item for item in chain.from_iterable(zip_longest(*batches)) if item]
            by_id = {item["id"]: item for item in items}
            return [by_id[item_id] for item_id, _ in Counter(item["id"] for item in items).most_common()]

        tracks = [
            RecommendedTrack(
                name=t["title"],
                artist=t["artist"],
                url=f"https://www.deezer.com/track/{t['id']}",
                image_url=t["image_url"],
            )
            for t in ranked([radio for radio, _ in similar])
            if (t["title"].lower(), t["artist"].lower()) not in known_tracks
        ]
        artists = [
            RecommendedArtist(name=a["name"], url=f"https://www.deezer.com/artist/{a['id']}", image_url=a["image_url"])
            for a in ranked([related for _, related in similar])
            if a["name"].lower() not in known_artists
        ]
        return tracks[:60], artists[:24]

    async def _search_deezer_playlists_for_artist(self, deezer: DeezerService, artist_name: str) -> list:
        try:
            return await deezer.search_playlists(artist_name, limit=3) or []
        except Exception as e:
            logger.warning(f"Playlist search failed for {artist_name}: {e}")
            return []

    def _collect_unique_playlists(self, search_results: list) -> list[RecommendedPlaylist]:
        seen_ids: set = set()
        playlists = []
        for results_batch in search_results:
            for p in results_batch:
                if p["id"] not in seen_ids:
                    playlists.append(
                        RecommendedPlaylist(
                            id=p["id"],
                            title=p.get("title", ""),
                            image_url=p.get("image_url"),
                            track_count=p.get("track_count", 0),
                            source="deezer",
                            url=p.get("url") or f"https://www.deezer.com/playlist/{p['id']}",
                        )
                    )
                    seen_ids.add(p["id"])
        return playlists

    async def _fetch_playlists(self, seed_artists: list[str]) -> list[RecommendedPlaylist]:
        artist_names = seed_artists[:5]
        if not artist_names:
            return []
        deezer = DeezerService()
        search_results = await asyncio.gather(
            *[self._search_deezer_playlists_for_artist(deezer, name) for name in artist_names]
        )
        return self._collect_unique_playlists(search_results)[:15]

    async def get_recommendations(
        self, user: User, source: str = "auto", force_refresh: bool = False
    ) -> RecommendationResponse:
        provider_name = self.provider.name if self.provider else "none"
        cache_key = f"rec:{user.id}:{provider_name}"

        if not force_refresh:
            cached = await self._get_cached_recommendations(cache_key)
            if cached:
                return cached
        else:
            logger.info(f"Force refresh: clearing cache for user {user.id}")
            await self.cache.delete(cache_key)

        variety = force_refresh

        seed_tracks, seed_artists = await self._gather_seeds(variety)
        tracks, artists = await self._recommend_from_deezer(seed_tracks, seed_artists, variety)
        playlists = await self._fetch_playlists(seed_artists)

        used_source = f"{provider_name}+deezer" if (tracks or artists or playlists) else "unknown"

        response = RecommendationResponse(
            tracks=tracks,
            artists=artists,
            playlists=playlists,
            source=used_source,
            cache_status="miss",
            provider=provider_name,
            generated_at=datetime.now(),
        )

        if tracks or artists or playlists:
            logger.info(
                "Caching recommendations for user %s: %d tracks, %d artists, %d playlists",
                sanitize_log(user.id),
                len(tracks),
                len(artists),
                len(playlists),
            )
            try:
                await self.cache.set(cache_key, response.model_dump_json(), expire=86400)
            except Exception as e:
                logger.error(f"Failed to cache recommendations: {e}")
        else:
            logger.warning(f"No recommendations generated for user {user.id}")

        return response
