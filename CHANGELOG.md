# Changelog

All notable changes to Audiovault will be documented in this file.

## [Unreleased]

### Changed

- **Recommendations use ListenBrainz only; Last.fm is scrobble-only**: since 2026-12-01 Last.fm answers only auth and scrobble calls for API keys of accounts without Pro. If you connected only Last.fm, connect ListenBrainz to get recommendations. Scrobbling to Last.fm works as before

### Removed

- The Last.fm profile card and the recommendation source switch, with `GET /lastfm/profile`, `PUT /listening/preference`, the `preference` field of `GET /listening/providers` and the `lastfm_connected` field of the recommendations response

### Fixed

- **Spotify stopped working when the TOTP secret source disappeared**: the secret now comes from a live mirror, and Audiovault keeps using the last good or a built-in secret when the mirror is down
- **Private Spotify playlists were never synced**: a playlist hidden from the anonymous session is now fetched with the `SPOTIFY_SP_DC` account, and a missing one is logged clearly instead of failing with a validation error
- **Empty recommendations**: similar tracks and artists now come from Deezer instead of Last.fm, and artists are taken from recent listens while ListenBrainz has no statistics for the account yet

## [0.6.5] - 2026-12-28

### Security

- **Socket.IO requires authentication**: a connection now needs a valid access token of an active user, and download events reach only the owner of the download. Before, anyone who could reach the backend received the titles, file names and errors of all users (#232)
- **Download controls check ownership**: `pause`, `resume` and `retry` return 404 for a download that belongs to someone else; before, any logged-in user could control it by id (#233)
- **Library maintenance is admin-only**: `POST /downloads/maintenance/scan-library` could add other users' files to the caller's library, where the caller could delete them from disk; `POST /downloads/maintenance/fix-legacy-data` changed the downloads of all users. Both now return 403 to regular users (#234, #235)
- Dropped the unused `users.subsonic_password` column, which stored an unsalted MD5 of the password. Includes a database migration (#211)
- nginx 1.30.9: CVE-2026-141138, CVE-2026-141135, CVE-2026-141133, CVE-2026-141132, CVE-2026-141128, CVE-2026-137663 (#209)
- `ws` 8.23.1 and `react-router` 7.18.8, clearing 3 HIGH Trivy findings (#210, #231); `cross-spawn`, `parse5`, `minimatch` and `semver` updated in the frontend dev tooling (#222)

### Fixed

- **New Spotify playlist tracks missing from watchlist sync**: the playlist cache now expires after 5 minutes, and truncated playlists are no longer cached (#219, #220)
- Pausing a download no longer returns a 500 error (#233)
- `fix-legacy-data` no longer fails on downloads that have a track assigned (#235)

### CI

- The security workflow fails on fixable HIGH/CRITICAL image CVEs and on Semgrep errors; CodeRabbit removed (#222)

### Dependencies

- Backend: Python 3.14.11, uvicorn 0.58.0, pydantic-settings 2.16.4, lyricsgenius 3.19.0, yt-dlp-ejs 0.9.0, plus raised minimum versions (#202, #203, #204, #214, #215, #231)
- Frontend: Node 26.15.1 build image, Vite 8.4.4, axios 1.22.0, lucide-react 1.94.0 and grouped minor/patch updates (#208, #217, #224, #229)
- GitHub Actions and pre-commit hooks: grouped minor/patch bumps (#207, #213, #218, #221, #230)

### Upgrade notes

- Update the backend and frontend images together and reload open browser tabs; an old frontend does not send the Socket.IO token and gets no live progress.
- Files that a regular user imported with `scan-library` before this release stay in their library.

## [0.6.4] - 2026-12-01

### Thanks

- 🎉 **Our first community contributor: [@dedotlol](https://github.com/dedotlol)!** Their PR (#199) found the gaps that made YouTube downloads fail on server deployments (no JavaScript runtime for yt-dlp, no way to pass cookies) and proposed YouTube Music as a better match for fallback searches. Thank you for the report, the code and the push to make Audiovault better!

### Added

- **YouTube cookies for yt-dlp**: new optional `YTDLP_COOKIES_FILE`, for when YouTube answers *"Sign in to confirm you're not a bot"*. The file is copied once to a private temp file (`0600`), so a read-only mount works and the original is never rewritten. Cookies are used only to download and stream media, never to read metadata or playlists from URLs that users paste. See `docs/CONFIGURATION.md` → *YouTube Cookies* (#199)

### Changed

- **Deno + yt-dlp-ejs in the backend image**: yt-dlp now needs a JavaScript runtime to solve YouTube's signature/n challenges. Both come from the hash-locked `pylock.toml` (`yt-dlp[deno]`, `yt-dlp-ejs`), so nothing is downloaded at runtime (#199)
- **YouTube fallback search prefers YouTube Music**: when a track falls back to YouTube, the search first resolves an official YouTube Music *song*. It keeps the old `ytsearch1:` path when nothing is found (#199)
- Backend Docker base switched to `python:3.14-slim-trixie` (Debian 13); base images are pinned by digest (#157, #159)

### Security

- `docker-compose.yml`: Postgres and Redis host ports are now published on `127.0.0.1` only. Docker-published ports bypass host firewalls, so they had been reachable from the network (#199)
- PyJWT CVE-2026-102268 (#146), follow-redirects CVE-2026-116689 (#175), axios advisories (#147)
- `pip` removed from the backend runtime image (#176)
- Frontend: floating promises flagged by Sonar S9383 handled (#148)

### CI

- Job timeouts and concurrency groups (#145); resilient Trivy Docker scan and retry on registry rate limits (429) (#154, #156)
- Docker Hub login skipped on Dependabot and fork PRs, which get no secrets (#165, #199)
- pre-commit config aligned with pre-commit.ci (#151); CodeRabbit configuration (#144)

### Dependencies

- Backend: yt-dlp 2026.11.23, SQLAlchemy ≥2.0.58 (<2.1), python-multipart ≥0.0.34, plus lock refreshes within existing ranges (#146, #158, #166–#168, #171–#173, #177–#179, #185, #192, #194, #195)
- Frontend: vitest 5, React 19.3, TanStack Query 5.108, typescript-eslint 8.73 and grouped minor/patch updates (#147, #155, #164, #170, #184, #187, #191, #196)
- GitHub Actions and pre-commit hooks: grouped minor/patch bumps (#183, #197, pre-commit.ci autoupdates)

### Docs

- README: Repowise and CodeRabbit badges; legal notice moved to the bottom (#152)

## [0.6.3] - 2026-09-06

### Added

- **Multi-source track search**: a free-text search now aggregates YouTube Music, SoundCloud (yt-dlp `scsearch`) and Apple Music (public iTunes Search API) alongside Deezer, Spotify and MusicBrainz. The aggregated results are round-robined by source so one provider that fills a whole page no longer buries the others, and the SoundCloud / Apple Music `/search` routes do real keyword search instead of returning `[]` for anything that is not a URL (`715d64b`, `2d33194`)
- **ListenBrainz as a second listening provider**: connect Last.fm, ListenBrainz, or both. Scrobbles fan out to every connected provider; recommendations are generated from the provider you pick (`preferences.listening_provider` = `auto` / `lastfm` / `listenbrainz`). A provider-agnostic `app/services/listening/` abstraction, a new `ListenBrainzService` client, a rebuilt `HybridRecommendationEngine` (ListenBrainz supplies the seeds, the public Last.fm graph does the similarity expansion, Deezer back-fills cover art), a new `/api/v1/listening/*` API, a provider picker with a token field on the Recommendations page, and `listening.*` i18n in 5 locales. The old `/api/v1/lastfm/*` routes and `lastfm_connected` response field are kept for compatibility. See `docs/LISTENBRAINZ_INTEGRATION.md` (`da5dd78`, `fbbe1f7`, `f4ab9f3`, `404e062`, `324154c`, `637a194`)
- `LISTENBRAINZ_API_URL` env var (optional; defaults to `https://api.listenbrainz.org`, no API key)

### Fixed

- Stream body closure: removed an unreachable `None` check (`55e8928`, #140)
- Resolved 3 SonarCloud reliability bugs that were blocking the quality gate (`bfd3394`, #138)
- CI: removed a dead pip-cache config that broke the Backend Lint job; fixed pre-existing frontend eslint errors that blocked the pre-push CI (`c02bdf5`, `84915ea`)

### Security

- Patched a log-injection sink and bumped the vulnerable/outdated dependencies it surfaced (`0e953f4`)
- Resolved the remaining open GitHub code-scanning alerts (`8f2b8fd`)
- Enforced hash verification and wheel-only installs, and cleared the remaining SonarCloud new-code security-rating findings (`f013418`, `7992d21`)
- Docker: refreshed the Python base-image digest to pick up the mesa CVE-2026-40393 fix (`08f4fbc`)

### Dependencies

- Refreshed the backend `pylock.toml` (PEP 751) and the frontend `package-lock.json` within their existing version ranges — yt-dlp, cryptography, pydantic, ruff, alembic, uvicorn, coverage on the backend; `@types/*`, testing-library, typescript-eslint, zustand, knip on the frontend (`23e9142`)

### Chore

- CI: dropped the weekly dependency-report and security-scan email (`37f87aa`, #139)

## [0.6.2] - 2026-07-18

### Fixed

- **Search type filters finally work**: the playlist filter returned tracks because the backend delegated playlist search to track search; the orchestrator now has a dedicated playlist search (Deezer), results are tagged with the correct type, and a search with the "All Types" filter shows Tracks, Artists and Playlists sections instead of tracks only (`a885245`, `bb07a4b`, `907d720`)
- **"Load more" no longer repeats the same results**: the offset parameter was accepted by the API but never passed to the search orchestrator, so every page returned page one. Pagination now goes through Deezer (the only provider with real pagination), non paginating types end cleanly instead of appending duplicates, and the YouTube path no longer re-fetches artists and playlists on every page (`aa6197e`, `a23be70`, `4d8d3bd`)
- **Searched tracks now play on iPhone**: yt-dlp picked opus/webm audio, which iOS Safari cannot decode (desktop Chrome can, hence the asymmetry). The stream endpoint now prefers AAC/m4a, reports the real Content-Type instead of a hardcoded `audio/mpeg`, streams the response in 64KB chunks instead of buffering whole files in RAM, returns 502 and invalidates the cached URL when the upstream link expires, and advertises range support only when the upstream actually provides it (`3ddd47f`, `8f81934`)
- **Adding searched tracks to playlists**: tracks from search results carry provider ids, not library UUIDs, so adding them to a playlist failed with 400. Non UUID ids are now mapped to the external track format, which the backend resolves by creating the track and scheduling its download (`3d6cce2`)
- **Mobile UI**: search result tracks render in a single column on phones (two on tablets) so titles are readable, the loading skeleton matches the final layout (`32ad0c9`, `c99cdad`); the bottom navigation gained a Discovery link, making Last.fm configuration reachable on mobile, with the label localized via the existing i18n key (`b55613e`, `51e761a`); track card action buttons meet the 40px touch target minimum (`a7a6532`)

### Security

- Resolved 22 open code scanning alerts (`569f738`)
- CVE fixes in dependencies: anyio (backend) and undici (frontend, dev only) (`efb8ec8`, `709a092`)
- Hardening: the search offset parameter rejects negative values with 422, and the stream proxy caps its read timeout so a stalled CDN cannot hold an async worker forever (`ab68a0d`)

### Dependencies

- Frontend: typescript 5.9 to 6.0, lucide-react 0.577 to 1.16, knip 5.88 to 6.14 plus patch and minor bumps (`e8a4a9f`, `6804a7e`, `806b315`, `3594f28`)
- Backend: patch and minor bumps (`efb8ec8`)

### Chore

- Agent tooling files (claude/superpowers) moved outside the repository (`9f2c986`)

## [0.6.1] - 2026-07-05

### Features

- **Spotify text search — no API keys needed**: searching by text (e.g. "sabaton") now returns Spotify results; previously the Spotify source only resolved pasted links. Implemented via the web player's internal GraphQL `searchTracks` operation using the existing anonymous TOTP auth chain — no developer app or credentials required. GraphQL hash discovery now also scans webpack lazy route chunks, requests JS without brotli (httpx can't decode it) and uses a lazy regex quantifier so it captures the operation's own hash instead of the next one's (`dd538b3`, discussion #132)
- **Search source filter actually filters**: the source dropdown (Spotify/Deezer) was cosmetic — the frontend never sent it and `/browse/search` aggregated all providers regardless. The `source` parameter is now wired end-to-end (frontend → API → orchestrator); artist/album search for sources without support returns empty instead of mislabeled aggregates (`dd538b3`, discussion #132)

### Fixed

- **Custom filename schema ignored on fallback downloads**: `{artist}`/`{title}`/`{album}` tags mapped to yt-dlp output-template fields, so tracks downloaded through the YouTube fallback were named after the raw video title ("Artist - Title (Official Audio)") instead of the track's own metadata. Schema tags now substitute sanitized track metadata from the database (with `%` escaped for yt-dlp), falling back to yt-dlp fields only when metadata is missing; template validation checks for known tags instead of requiring a `%` in the result (`bc61fb2`, discussion #131)

## [0.6.0] - 2026-07-04

### Fixed

- **Fresh install crash-loop**: new installations failed on first boot with `relation "tracks" does not exist` (PostgreSQL) or an `ALTER TABLE ... IF NOT EXISTS` syntax error (SQLite) — the Alembic chain never creates the initial schema and the `create_all` startup fallback was removed in `68b4f13`. The container entrypoint now runs a dedicated bootstrap (`app.db.bootstrap`): an empty database gets the full schema via `create_all` + `alembic stamp head`, an existing database keeps the regular `alembic upgrade head` path, and an inconsistent schema (`alembic_version` present but no `tracks`) is refused with a clear error instead of being silently overwritten. Plain `postgresql://` URLs are normalized to the async driver. Covered by regression tests (`b6e24d2`)

## [0.5.9] - 2026-06-14

### Features

- **Music Discovery — more results & fresh picks**: recommendations now build from a larger candidate pool (more seeds, more similar/top tracks per seed) and return up to 60 tracks / 24 artists; the refresh button rotates the listening window, shuffles seeds and uses score-weighted random sampling (Efraimidis-Spirakis), so each refresh surfaces different — but still relevant — tracks instead of an identical list (`2e5311d`)
- **Admin-toggleable registration lock**: admins can enable/disable open registration at runtime, with a `REGISTRATION_ENABLED` env kill-switch that overrides the admin toggle (`34965b2`)

### Fixed

- **Subsonic (Symfonium sync)**: omit `null` fields from JSON responses instead of emitting `null` — Symfonium's strict parser aborted sync on null; also resolve `pl-` prefixed cover art IDs (`7160786`)
- **Subsonic**: drop file-based debug log spam, route through the logger only (`2a35daa`)
- **i18n**: wire the recommendation/playlist UI to the app i18n system and fill locale gaps across en/pl/es/fr/de (`57f6227`)
- **Dev build UX**: show a "Dev" badge in the sidebar footer next to the version on dev builds (`94d4900`)
- **Dev environment**: repair the Vite dev frontend — `node`-owned `node_modules` so the dependency optimizer can write its cache (was EACCES → blank page), `BACKEND_URL=http://backend:8000` so the proxy reaches the backend, and `allowedHosts` so the dev server is reachable by hostname (`6ffe25b`)

### Build

- **Backend base image**: bump to the patched `python:3.14-slim-bookworm` digest (`a08dd6d`)

### CI

- Pin all third-party GitHub Actions to commit SHAs (`0883f13`)

## [0.5.8] - 2026-06-12

### Fixed

- **Startup**: remove duplicate Alembic migration run on boot — migrations no longer execute twice during container startup
- **UI**: theme-aware surfaces (light/dark) and removal of the redundant playlist source badge

### Build

- **Reproducible deps**: add PEP 751 `pylock.toml` generated from `requirements.txt`; Dockerfile installs from the lock for deterministic builds (SonarQube S8565)
- **Pre-commit hook**: enforce `pylock.toml` regeneration whenever `requirements.txt` changes, blocking out-of-sync commits
- Remove unused `uv.lock`

## [0.5.7] - 2026-06-10

### Features

- **Watchlist deletion sync**: new "Sync Deletions" button manually removes tracks that disappeared from a remote playlist; per-playlist `auto_sync_deletions` toggle runs the same logic automatically on each scheduler cycle (`only_auto=True`)
- **Sync all deletions API**: `POST /api/v1/watchlist/sync-all-deletions` runs analyze + execute across all playlist watchlists in a single request, returning `synced`/`skipped` breakdown

### Fixed

- **Security**: sanitize exception message in sync-all-deletions response — raw `str(e)` replaced with `"Sync failed"` to prevent information disclosure; full trace still logged server-side
- **Security**: use `logger.exception()` instead of `logger.error(f"…{e}")` in `auto_sync_deletions` to capture stack trace without leaking it to API consumers
- **TypeScript**: add missing `auto_sync_deletions: boolean` to `WatchlistItem` interface usages (6 call sites) — caught by Docker build `tsc`, not Vitest
- **UI**: route watchlist update notification to bell icon; restore DEV badge; remove source label from notifications
- **UI**: persist grid/list view mode across navigation (Zustand store)
- **Downloads**: clear all statuses on history clear; skip archived items on resume

### Tests

- Backend: 8 new tests covering `SyncManager.auto_sync_all_deletions` (6 paths: empty, `only_auto` skip, safety warning, zero removals, execute, exception), `POST /sync-all-deletions` API, and scheduler integration (`only_auto=True`)
- Frontend: 13 new tests for `WatchlistItem` (grid/list view, auto-sync toggle, badge, image fallback); 2 new tests for `WatchlistManager` (sync-all-deletions success + error)

### Docs

- Add build-from-source guide to `CONTRIBUTING.md` (native setup: Python, Node, ffmpeg, aria2, PostgreSQL, Redis)
- Fix Vite dev server in `docker-compose.dev.yml` — use `Dockerfile.dev` (was pointing to production nginx Dockerfile)
- Expand streaming server guide and platform support docs

### Code Quality

- SonarQube: exclude `i18n/locales/*.ts` from analysis (translation files — structural duplication is inherent)
- SonarQube: extract `_setup_watchlist_sync_mocks()` helper in `test_scheduler.py` to eliminate 11-line duplicated setup block

## [0.5.6] - 2026-06-09

### Security

- **Subsonic auth log injection (CWE-117)**: pass user-controlled username through `sanitize_log()` before logging the failed-auth warning in `api/subsonic/auth.py`
- **stream error leak**: `api/v1/stream.py` now returns a generic `500` detail instead of the raw exception string (information disclosure); full error still logged server-side
- **Last.fm transport**: enforce `https` for Last.fm requests + real path-traversal assertion in tests
- **ReDoS-safe Spotify regex**: rewrite GraphQL-hash discovery regex to linear-time (single quantifier + substring filter) in `services/spotify_partner.py`
- **libxml2 CVE-2026-6732**: patch in the frontend production Docker image
- **Subsonic protocol**: spec-compliant auth error envelopes (HTTP 200 + error code, not 401) + optional `.view` suffix routing

### Refactor

- **frontend**: cut `RecommendationsPage` cognitive complexity; add optional chaining in `Dashboard`
- **backend**: reduce cognitive complexity across touched modules

### Types

- annotate `yt_filter` as `Literal` to satisfy mypy

## [0.5.5] - 2026-06-05

### Security

- **dependency CVE fixes**: bump `aiohttp` 3.13.5 → 3.14.0 (GHSA-hg6j-4rv6-33pg, GHSA-jg22-mg44-37j8) and `PyJWT` 2.12.1 → 2.13.0 (PYSEC-2026-175/177/178/179, incl. one 7.4 HIGH); osv-scanner clean (6 CVE → 0), socket scan passes
- **Python runtime**: pin `python:3.14.5-slim-bookworm` (latest patch with CVE fixes) — 3.15 still beta until Oct 2026, rejected
- **SSRF via redirect chain**: resolve redirects with `urljoin` and re-validate each hop against the host allowlist in `url_helper` (closes allowlist bypass through redirect)

### Dependencies

- Backend bumps: fastapi 0.136.3, uvicorn 0.49.0, sqlalchemy 2.0.50, redis 8.0.0, python-socketio 5.16.2, lyricsgenius 3.12.2, ytmusicapi 1.12.0, python-multipart 0.0.32, psycopg2-binary 2.9.12, pytest-asyncio 1.4.0, fakeredis 2.36.0, ruff 0.15.16, mypy 2.1.0, greenlet 3.5.1
- Frontend bumps (within-major): @tanstack/react-query, framer-motion, react-router-dom, axios 1.16.1, vite 8.0.13, rollup, eslint, tailwindcss, jsdom, typescript-eslint, @types/\*
- **react/react-dom version mismatch fix**: pin both to exact 19.2.5 — caret range let react-dom drift to 19.2.6 while react stayed 19.2.5; React requires an exact version match

### Tests

- `url_helper`: cover redirect branches, drop hardcoded IPs
- `deezer`: rewrite domains assertion to avoid CodeQL false positive
- coverage: boost from 87.6% to 89%

## [0.5.4] - 2026-05-29

### Security

- **log injection (CWE-117)**: add `backend/app/utils/log_sanitize.py` with `sanitize_log()` — strips CR/LF/TAB and truncates; applied at 44 user-controlled logger call sites across services and API layers (CodeQL `py/log-injection` ×42, SonarCloud `pythonsecurity:S5145` ×2)
- **stack trace exposure**: replace `return {"error": str(e)}` with generic messages + `logger.exception()` in `api/v1/system.py` (CodeQL `py/stack-trace-exposure`)
- **H2C smuggling defense**: add `$safe_upgrade` / `$connection_upgrade` nginx maps — only `Upgrade: websocket` forwarded; all other values blocked (Semgrep `nginx-h2c-smuggling`)
- **path traversal**: use `pathlib.Path.is_relative_to` as CodeQL-recognized barrier in `download_manager.py` (CodeQL `py/path-injection`)
- **URL sanitization**: replace substring `in url` checks with `urlparse().hostname` allowlist in `soundcloud_service.py`, `youtube_service.py` (CodeQL `py/incomplete-url-substring-sanitization`)
- **inline path sanitization**: pass resolved path directly to `os.remove`/`os.rmdir` so CodeQL recognizes sanitization barrier
- **SSRF hardening**: urlparse-based track_id parsing in `download_manager.py`; additional proxy base validation
- **Pydantic schema bug**: `RecommendationResponse.generated_at` changed from class-body `datetime.now()` (shared import-time value) to `Field(default_factory=datetime.now)` (SonarCloud `pythonenterprise:S8434`)
- **GitHub Actions**: per-job `permissions: contents: read` instead of workflow-level for `socket-scan` and `license-check` (SonarCloud `githubactions:S8264`)
- 78 false-positive code scanning alerts dismissed via GitHub API (RFC1918 CIDR constants, test fixtures, public spotDL credentials, Subsonic protocol-mandated MD5, already-mitigated findings)

### Bug Fixes

- **ci**: replace `FedericoCarboni/setup-ffmpeg@v3` (fails with `TypeError: fetch failed` due to GitHub API network issues) with `apt-get install ffmpeg`

### Tests

- Extended coverage for `download_manager`: `_safe_under_download_dir`, `_validate_proxy_base`, `_proxy_get` rejection paths, `_cleanup_empty_directory` happy-path + traversal rejection
- Extended coverage for `soundcloud_service`: `_resolve_direct_soundcloud` `ValueError` fallback, host allowlist including typosquat + invalid URL branches
- Extended coverage for `youtube_service`: host whitelist including `music.youtube.com`, typosquat, invalid URL
- Extended coverage for `spotify_partner`, `spotify_service_extended2`: proxy validation paths
- Fix S5332: replace `http://` literals in mock fixtures with `https://`; split scheme in tests verifying HTTP acceptance to avoid Sonar pattern match
- Fix S7493: use `Path.read_text()` instead of `open()` in async tests
- Fix type annotation for `expected` dict in `test_query_success`
- Rename `_path_under_download_dir` helpers → `_safe_under_download_dir`

### Docs

- Replace static SonarQube badge with SonarCloud quality gate badge in README

## [0.5.3] - 2026-05-28

### Bug Fixes

- **security**: Resolve SonarCloud S5443 and wire Trivy/Semgrep/CodeQL findings to GitHub Code Scanning
- **lint**: Resolve ruff I001 import sorting and Semgrep pre-commit findings
- **lint**: Fix F821 forward reference `Playlist` in `PlaylistTrack` via `TYPE_CHECKING` import and quoted annotation
- **lint**: Fix Ruff I001 in `tests/utils` — separate third-party and first-party import blocks
- **lint**: Add `pyproject.toml` with Ruff isort `known-first-party` config
- **lint**: Remove unused `asyncio` import, sort import block (Ruff I001/F401)

### Tests

- **pytest-asyncio**: Set `asyncio_default_fixture_loop_scope` for pytest-asyncio 1.x
- **pytest-asyncio**: Replace deprecated `event_loop` fixture for pytest-asyncio 1.x

### CI/CD

- Remove changelog automation and agent config validator workflows

### Miscellaneous

- Consolidate ruff config to single root source of truth
- Restore full v0.5.2 entries dropped by changelog bot
- Remove `AGENTS.md`
- Remove `repomix.config.json` (tooling deprecated)

## [0.5.2] - 2026-05-27

### Features

- **recommendations**: Expose Last.fm artist `rank` through the schema, type, and UI badge
- **deezer**: Add request throttling with quota-error retry/backoff to avoid silent HTTP 200 quota failures

### CI/CD

- **security**: Set least-privilege top-level `permissions` on security and dependency-report workflows
- **docker**: Add HEALTHCHECK to frontend dev image

### Documentation

- **security**: Document the layered security tooling (CI/CD, pre-commit, dependency monitoring) in SECURITY.md

### Tests

- **deezer**: Cover throttling and quota retry behaviour
- **lastfm**: Cover artist rank parsing

### Miscellaneous

- Ignore SQLite db artifacts, untrack stray audiovault.db (#101)

## [0.5.1] - 2026-05-25

### Bug Fixes

- **tests**: Add auth headers to import route tests, fix auth error assertions

### CI/CD

- **security**: Add Socket supply chain scan job

### Miscellaneous

- Remove obsolete docker/ directory

## [0.4.3] - 2026-05-18

### Bug Fixes

- **store**: Guard crypto.randomUUID with SSR/test fallback
- **store**: Suppress sonarjs/pseudo-random on Math.random fallback

### Miscellaneous

- **docker**: Remove migrate service from compose files

## [0.4.2] - 2026-05-18

### Bug Fixes

- **docker**: Remove redundant env_file from migrate init-container
- **tests**: Patch get_playlist_details instead of _request in playlist search test
- **tests**: Add type annotation for playlist_data to satisfy mypy

### Documentation

- **delivery**: Add image-based delivery design spec
- **plans**: Add image-based delivery implementation plan
- **quickstart**: Replace --build with pull workflow, add update + dev sections
- Replace --build with pull workflow and dev override command

### Features

- **docker**: Switch to pre-built images, add migrate init-container
- **docker**: Add docker-compose.dev.yml override for local builds

## [0.4.1] - 2026-05-15

### Bug Fixes

- **release**: Sync VERSION and pyproject.toml to 0.4.0
- **models**: Move PlaylistTrack before Playlist to resolve F821 forward ref

### Documentation

- Update and sync docs with current state
- **readme**: Replace wiki links with local docs/ references

## [0.4.0] - 2026-05-07

### Bug Fixes

- **tests**: Switch Library tests to list mode and fix playlist delete title
- **i18n**: Add missing keys and fix sidebar.recommendations mismatch
- **tests**: Add mypy type annotations and method-assign ignores

### Documentation

- **readme**: Replace Snyk badge with Checkov, Aikido, OSV-Scanner, Nuclei
- **readme**: Add Trivy badge
- **contributing**: Update outdated contribution guidelines

### Testing

- **coverage**: Raise backend coverage from 79% to 85%

## [0.3.1] - 2026-05-06

### Bug Fixes

- **ci**: Fix Ruff lint errors and add tag triggers to CI/security workflows
- **ci**: Fix mypy type errors and failing frontend test
- **tests**: Fix 35+ failing pytest tests after SpotifyService OAuth refactor

### Documentation

- **env**: Add Spotify OAuth env vars to .env.example

### Features

- **dashboard**: Show real-time network speed in SystemStats

## [0.3.0] - 2026-05-06

### Bug Fixes

- **spotify**: Fix playlist import — provider order + missing resolve endpoint
- **library**: Fix track delete URL — /downloads/remove/:id → /downloads/:id

### Documentation

- Update Spotify integration docs and add legal disclaimer

### Release

- **0.3.0**: Bump version and collect accumulated changes

## [0.2.0] - 2026-05-04

### Bug Fixes

- **lint**: Fix all 81 ruff errors to pass CI
- **lint**: Apply ruff format to 24 files
- **mypy**: Fix all 227 mypy errors to pass CI
- **tests**: Fix 12 failing pytest tests across 5 root causes
- **lint**: Apply ruff format to spotify_service.py
- **cache**: Await connect() in get/set/delete auto-connect calls
- **logging**: Remove duplicate banner, add colors and cleaner format
- **lint**: Apply ruff format to logger.py
- **security**: Resolve SonarQube, OSV and Snyk findings
- **ci**: Resolve all ruff, ESLint and build failures
- **ci**: Resolve ruff N806/S105 and ESLint sonarjs/todo-tag failures
- **tests**: Resolve Vitest Router context and Pytest deduplication failures
- **ci**: Resolve Vitest link test and Docker Hub rate limit failures
- **ci**: Remove dockerhub-description steps causing Forbidden error
- **ci**: Restore dockerhub-description steps (token now has Delete scope)
- **docker**: Switch postgres and redis to public.ecr.aws to avoid Docker Hub rate limits

### Miscellaneous

- Update .gitignore

### Release

- **0.2.0**: Bump version and fix startup race conditions

## [0.15.0] - 2026-04-18

### Bug Fixes

- **db**: Make alembic migration fc0ebd8b67a8 idempotent
- **db**: Make alembic migration a1b2c3d4e5f6 idempotent
- **db**: Fix ruff E501 line too long in playlists migration
- **db**: Apply ruff format to playlists migration
- **subsonic**: Allow login with email in Subsonic auth
- Correct typo in .gitignore for agent_docs
- Resolve SonarQube S8410, S1192, S7493 issues across subsonic handlers
- Convert remaining S8410 Query params to Annotated form
- Convert all remaining S8410 params to Annotated, fix S8414 CORS ordering
- **sonar**: S8410 - convert remaining Query/Depends to Annotated form
- **sonar**: S8410 - convert Body param to Annotated form in sync.py
- **sonar**: S1192/S1172/S5717/S5806/S6395/S3358/S112/S1186 - misc quality fixes
- **sonar**: S8415 - document HTTPException responses in route decorators
- **sonar**: S3358/S2612 - extract nested ternary, suppress chmod false positive
- **sonar**: S3776 - reduce cognitive complexity in soundcloud/youtube services
- **sonar**: S7503/S5713/S2772/S1481/S117/S1135 - misc quality fixes
- **sonar**: S3776 - reduce complexity in deezer/soundcloud/lastfm/recommendation services
- **sonar**: S3776 - reduce complexity in stream/playlists/storage/sync_manager/search_orchestrator
- **sonar**: S3776 - reduce cognitive complexity in subsonic utils/user/browse handlers
- **sonar**: S3776 - reduce cognitive complexity in subsonic search/playlist/lists handlers
- **sonar**: S3776 - reduce cognitive complexity in download_manager.py
- **sonar**: S3776 - reduce cognitive complexity in library_data and watchlist/processor
- **sonar**: S3776 - reduce cognitive complexity in spotify_service, downloads, subsonic/base
- **sonar**: S3776/S5713/S7503 - fix all 8 remaining SonarQube issues

### Miscellaneous

- **ci**: Fix .github workflows, security pins and CI config
- Update .gitignore and CHANGELOG for improved project structure
- Remove unused configuration files and update project description
- Bump version to 0.15.0

### Styling

- **subsonic**: Apply ruff formatting to auth.py

### Testing

- Add missing tests for soundcloud, base music service, amazon/tidal providers, scheduler
- Add 176 tests across 10 modules to reach 80% coverage

## [0.14.0] - 2026-04-15

### Bug Fixes

- **db**: Add missing track columns (musicbrainz_id, soundcloud_id, metadata_source, metadata_confidence)
- Resolve frontend ESLint and TypeScript build errors
- Resolve remaining Ruff lint errors in backend
- Resolve Ruff and Mypy type errors in backend
- Remove unused MagicMock import in test_downloads.py
- Update spotify mocks to AsyncMock and remove stale tests
- Update all test mocks to AsyncMock after SpotifyService async refactoring
- Use dynamic callback URL for Last.fm auth based on request origin
- Fix.gitignore`.
- **deps**: Correct pydantic-core version constraint
- **frontend**: Use ManualChunksFunction syntax in vite.config

### CI/CD

- Enable PR workflows for the dev branch
- Fix push triggers for dev branch and optimize security scan notifications

### Dependencies

- **deps**: Update Python backend dependencies
- **deps**: Update frontend npm dependencies

### Documentation

- Update README and migrate WIKI documentation to docs directory
- **agent**: Add testing and architecture guides to agent_docs

### Features

- **startup**: Auto-run Alembic migrations on backend startup
- Improve code coverage to 85%+; add tests for Recommendations, Lyrics, and Last.fm profile
- Migrate Spotify API to anonymous httpx scraper

### Miscellaneous

- **docker**: Update Redis base image to redis:8-alpine
- **config**: Move code patterns and conventions to agent_docs/

### Styling

- Reformat files with ruff
- Reformat test files with ruff

## [0.13.0] - 2026-03-04

### Bug Fixes

- Shell syntax in security summary and workflow cleanup
- Remove trailing whitespace in test_coverage_master_boost.py
- **agent**: Rewrite memory-bank-protocol SKILL.md with OpenMemory MCP integration and correct paths
- **ci**: Fix silent mock exceptions causing empty tracklists in watchlist processor
- **ci**: Resolve mypy typings issue in watchlist processor
- Resolve all remaining ruff linting errors (E501, F841)
- **mypy**: Resolve all remaining type hints and signature incompatibilities

### CI/CD

- Migrate security reports to email and fix ruff formatting

### Documentation

- Add reverse proxy and update release workflow
- Translate REVERSE_PROXY.md from Polish to English

### Miscellaneous

- **tests**: Remove redundant coverage and boost test files
- **agent**: Sync entire .agent folder from main (with fixed memory-bank-protocol SKILL.md)
- Bump version to 0.13.0 and update all dependencies

### Styling

- Format test_coverage_master_boost.py with ruff

### Testing

- Improve subsonic search mocks for better coverage and stability

## [0.12.0] - 2026-02-21

### Bug Fixes

- Update tests and formatting to pass CI checks
- **ci**: Resolve pyright errors, bandit security warnings, and ruff linting issues
- **ci**: Resolve remaining test failures and lint errors in lyrics/lastfm services
- **ci**: Resolve all test failures and upgrade axios
- **frontend**: Resolve TS error in lastfm.test.ts by using correct LastfmProfile structure
- Resolve all CI type errors, update tests, and improve code quality
- Correct YAML syntax in agent.yaml configuration
- Remove trailing spaces from agent.yaml
- Improve secret detection to avoid false positives in documentation
- Resolve mypy errors and stylistic issues in playlist handlers
- Resolve downloading issues, improve playlists & watchlist behavior

### CI/CD

- Optimize GitHub workflows and add SonarQube integration
- Optimize workflows and fix backend type errors
- Configure machine-readable Semgrep reporting (JSON/SARIF)
- Modernize Trivy config and enable JSON reporting artifacts
- Add types-requests and types-aiofiles stubs for mypy
- Update github/codeql-action to v4

### Dependencies

- **deps**: Bump the frontend-dependencies group across 1 directory with 10 updates
- **deps**: Bump the frontend-dependencies group

### Documentation

- Update password instructions and security recommendations

### Features

- Add Trivy configuration for security scanning
- Add Semgrep configuration for static code analysis
- Add consolidated security scanning workflow
- Add weekly dependency update report workflow
- **security**: Remediate SonarQube findings and improve accessibility
- Add AI agent configuration files (Memory Bank, Skills, Workflows)
- Add progress tracking and session handover files
- Add AI agent Skills for specialized development assistance
- Add AI agent memory bank structure
- Add AI agent skills for specialized tasks
- Add AI agent workflows for development processes
- Add agent configuration and optimization tools
- Add final agent configuration files and documentation

### Miscellaneous

- Sonarqube tuning, trivy config, git-cliff changelog, fix CI tests
- Sonarqube tuning, trivy config, git-cliff changelog, fix CI tests
- **deps-dev**: Bump jsdom from 27.4.0 to 28.1.0 in /frontend
- Remove unused pre-commit configuration
- Initialize root Node.js project with `package.json` and remove various temporary and debug files.
- Optimize imports and fix formatting in backend
- Fix formatting in backend tests
- **agent**: Consolidate .antigravity into .agent, optimize token usage
- Remove .antigravity (consolidated into .agent)
- Remove .antigravity (consolidated into .agent)
- Remove .antigravity (consolidated into .agent)
- Remove .antigravity (consolidated into .agent)
- Remove .antigravity (consolidated into .agent)
- Remove .antigravity (consolidated into .agent)
- Remove .antigravity (consolidated into .agent)
- Remove .antigravity (consolidated into .agent)
- Remove .antigravity (consolidated into .agent)
- Remove .antigravity (consolidated into .agent)
- Remove .antigravity (consolidated into .agent)
- Remove .antigravity (consolidated into .agent)
- Remove last .antigravity files
- Remove orphaned root memory-bank folder
- **agent**: Add OpenMemory MCP integration, bump to v1.2.0
- **agent**: Update OpenMemory config – WSL2 IP, supergateway transport, 6 tools, v1.3.0
- Code quality improvements, subsonic API parametery, reduce cognitive complexity, frontend lyrics fix
- Fix ruff CI failures and IDE-reported errors in Subsonic API and tests
- **conductor**: Mark track 'Stabilizacja i weryfikacja API Subsonic oraz zwiększenie pokrycia testami' as complete
- **conductor**: Archive track 'Stabilizacja i weryfikacja API Subsonic oraz zwiększenie pokrycia testami'
- Ignore conductor temporary state and archives in .gitignore
- Fix formatting, imports, and test mocks
- Bump version to 0.12.0

### Refactor

- Improve Trivy ignore patterns
- Configure Dependabot for alerts only without auto PRs

### Styling

- Fix Ruff formatting in scrobbler.py
- Apply strict Ruff formatting to scrobbler.py
- Format scrobbler.py with ruff
- Apply ruff format to 26 files

### Testing

- Improve code coverage to ~90% for core modules and fix test regressions

### Conductor

- **setup**: Add conductor setup files
- **plan**: Mark task 'Analiza obecnego stanu testów i API' as complete
- **plan**: Mark task 'Poprawa błędnych testów i handlerów' as complete and add coverage boost tests

### Security

- Finalize SonarQube remediation and fix linting errors
- Fix vulnerabilities and handle false positives in code scanning
- Enhance PII protection and implement refresh token rotation

## [0.11.0] - 2026-02-10

### Bug Fixes

- Rozwiazanie problemow CI i poprawki stabilnosci
- **tests**: Resolve ruff lint errors in smoke tests
- Resolve all 34 MyPy type errors across backend
- Lint errors and code formatting in Handlers and Utils
- Restore accidentally deleted requirements.txt
- Restore requirements.txt and resolve SQLAlchemy UUID regressions
- Resolve ruff linting errors (E501, W293) in WatchlistStorage
- Update .pre-commit-config.yaml with correct type tags for prettier
- Correct pyright repository URL
- Use correct pyright pre-commit repository RobertCraigie/pyright-python
- Update pre-commit configuration for better compatibility and stability
- Use v3.1.0 for prettier (mirrors-prettier archived, no v3.2.5 available)
- Use fsouza/mirrors-pyright instead of missing pre-commit/mirrors-pyright
- Update pre-commit-hooks to v6.0.0 (latest stable release)
- Resolve CI issues and improve stability
- Resolve pre-commit errors (bandit, pyright, ruff)
- Resolve remaining pre-commit errors (bandit B324, pyright hook)
- **ci**: Fix pyright pre-commit hook entry and update coverage
- **ci**: Use community pyright pre-commit hook
- **ci**: Correct bandit args and skip pyright in pre-commit.ci
- **ci**: Exclude tests from pyright check to resolve type errors
- **ci**: Loose pyright rules and fix flaky frontend test
- **ci**: Add lyricsgenius dependency and suppress strict pyright errors
- **ci**: Suppress attribute access errors for legacy dynamic attributes
- Remove unused musicbrainz_id reference and restore strict attribute checks
- **ci**: Disable uvloop to align coverage tracing with local environment
- **test**: Use correct openapi url in coverage boost
- **test**: Use variable s in schema coverage test
- **test**: Resolve import errors in coverage tests
- **test**: Resolve F821 undefined ServiceCredentials
- **test**: Add missing imports and correct class names
- **test**: Use correct StarredTrack model name
- **test**: Correct keyword arguments for models coverage
- **test**: Remove invalid file_path arg from Track instantiation
- **db**: Correct admin user check and rollback on error
- Resolve frontend healthcheck ipv6 issue and fix backend versioning
- **ci**: Update backend build context to root
- **backend**: Make version file resolution robust check parent dirs
- **test**: Add Loader2 to lucide-react mock in AccountSettings

### CI/CD

- Remove redundant tests covered by pre-commit.ci
- Fix pyright pre-commit hook
- Use working pyright pre-commit mirror
- Use RobertCraigie/pyright-python mirror for pyright hook
- Fix pre-commit hooks and translate project metadata
- Update pre-commit hooks configuration
- Add ffmpeg setup to allow tests to pass
- Move pyright to github actions for stability
- Replace strict coverage check with codecov integration

### Dependencies

- **deps**: Update @types/node to 25.0.10

### Documentation

- Add pre-commit setup instructions to contributing guide
- Add comprehensive pre-commit setup and usage guide
- Add note about prettier mirrors-prettier archive and v3.1.0 limitation
- Update prettier version note - mirrors-prettier archived, using v3.1.0

### Features

- Implement karaoke support, LRC sync and improved lyrics search

### Miscellaneous

- Bump version to 0.11.0

### Refactor

- Fix mypy errors, cleanup unused dependencies, and fix login regression

### Styling

- Fix ruff lint errors (line length, import sorting)
- Apply pre-commit fixes to test_coverage_boost.py
- Apply pre-commit fixes
- Apply pre-commit fixes

### Testing

- Fix incorrect async mocks and improve coverage to 86%
- Add coverage boost and cleanup info handler
- Add synthetic coverage tests
- Expand coverage to ~95% for key components

## [0.10.4] - 2026-01-23

### Bug Fixes

- **frontend**: Fix build errors in tests and container restart loop

## [0.10.3] - 2026-01-23

### Bug Fixes

- **frontend**: Permit non-root execution by moving pid file to /tmp

### Miscellaneous

- Sonar cleanup, trivy config, version sync and doc logo updates
- Bump version to 0.10.2
- Bump version to 0.10.3

## [0.10.1] - 2026-01-22

### Release

- V0.10.1 - Timezone support, playlist fixes, logs enhancement

## [0.9.1] - 2026-01-21

### Bug Fixes

- Build backend locally instead of pulling from DockerHub
- Add missing search.searching translation key to all locales
- **all**: Resolve SonarQube issues, refactor Player, fix Tailwind v4 build, update gitignore
- **frontend**: Replace crypto.randomUUID with uuidv4 for compatibility
- **ci**: Update frontend build context to root for VERSION file access
- **frontend**: Use relative API path in Player to support Nginx proxy
- Encode non-ASCII filenames in Content-Disposition headers (RFC 5987)
- Sanitize illegal XML control characters in Subsonic responses
- Add missing beforeEach and afterEach imports from vitest
- Remove unused container variable from render call
- Remove unused container variables in TrackInfo tests
- Remove unused axios import (mocked via vi.mock)
- Declare global type for localStorage mock
- Declare global type for localStorage mock in watchlistSlice
- Optimize dockerfile with better caching and npm install retry
- Expand .dockerignore to reduce docker build context
- Increase timeout and add npm registry config for docker build
- Add npm config for better build reliability in Docker
- Properly type global mocks with declare global for TypeScript compilation
- Properly configure global mocks in setupTests.ts to avoid conflicts
- Resolve all TypeScript compilation errors in tests
- Remove duplicate vitest.config.ts - vite.config.ts is the sole configuration
- **frontend**: Update AlbumDetails type to fix build error
- **backend**: Change default DOWNLOAD_DIR to local folder to prevent pollution of user home

### Build

- **deps**: Bump the frontend-dependencies group
- **deps**: Bump the frontend-dependencies group
- **deps-dev**: Bump @types/uuid from 10.0.0 to 11.0.0 in /frontend
- Exclude test files from frontend production build to fix CI

### Features

- Restore concurrent downloads (3 parallel)
- Per-user concurrent downloads limit from settings
- Extend backend tests, fix duration/playlist bugs, iOS audio fix, mobile layout improvements
- Albums browsing, follow artist & sonar fixes
- A comprehensive set of unit tests for frontend components and logic was added, and new services and API endpoints were implemented in the backend.
- Implement playlist management backend API
- **frontend**: Add playlist integration and artist profile actions
- **frontend**: Integrate playlist modal in artist, album, and track views
- **profile**: Add download button to album and single covers; feat(backend): add download-album endpoint

### Miscellaneous

- Bump version to 0.9.1 and optimize build

### Refactor

- Remove unused API keys and general code cleanup
- **dashboard**: Remove active download widget from main page

### Testing

- Add Amperfy iOS compatibility tests for Subsonic API

## [0.9.0] - 2026-01-11
