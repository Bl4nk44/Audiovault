# ListenBrainz Integration Guide

Audiovault uses [ListenBrainz](https://listenbrainz.org), MetaBrainz's
open-source scrobbling service, for recommendations and scrobbling. It is free
and is the only source of recommendations.

You can also connect [Last.fm](./LASTFM_INTEGRATION.md) as a second scrobbling
target. Scrobbles are sent to every connected provider.

## Features

- **Scrobbling** ("submitting listens") to your ListenBrainz profile.
- **Recommendations** built from your ListenBrainz listening history
  (top recordings, top artists, recent listens). Similar tracks and artists
  come from Deezer, which needs no key.
- **Now Playing** updates while a track is playing.

## Setup

No application registration and no server-side API key are needed.

### Step 1 — get your token

1. Log in to [listenbrainz.org](https://listenbrainz.org).
2. Open **[Settings](https://listenbrainz.org/settings/)**.
3. Copy your **User token**.

### Step 2 — (optional) self-hosted instance

Only if you run your own ListenBrainz server, set the base URL in `.env`:

```bash
LISTENBRAINZ_API_URL=https://your-instance.example.org
```

The default is `https://api.listenbrainz.org`.

### Step 3 — connect in the app

1. Open the **Recommendations** page.
2. In the **ListenBrainz** row, paste your token and click **Connect ListenBrainz**.
3. The token is validated against ListenBrainz and stored encrypted.

## Notes

- The stored token is encrypted at rest (`service_credentials` table).
- ListenBrainz `recommendation/tracks` (its own precomputed recommendations)
  is not consumed yet — seeds come from your listening stats and are expanded
  via Deezer. This may change in a future release.

## Troubleshooting

- **"ListenBrainz authentication failed"**: the token is wrong or expired —
  copy it again from the ListenBrainz settings page.
- **Few or no recommendations**: you need some listening history on
  ListenBrainz.
