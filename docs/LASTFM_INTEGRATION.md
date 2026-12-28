# Last.fm Integration Guide

Audiovault can scrobble what you play to your Last.fm profile. This guide explains how to set it up.

> **Last.fm is scrobble-only.** Since 1 December 2026 Last.fm returns listening
> history, profile data and similar tracks only to API keys owned by a Pro
> account. Free accounts can still connect and scrobble with an existing key, but
> new keys can only be created with Pro
> ([announcement](https://support.last.fm/t/api-update-pro-will-not-be-required-to-use-scrobbling-methods/121188)).
> Recommendations come from **[ListenBrainz](./LISTENBRAINZ_INTEGRATION.md)**,
> which is free. You can connect both.

## Features

- **Scrobbling**: Automatically record your listening history to your Last.fm profile.
- **Now Playing** updates while a track is playing.

## Setup Instructions

To scrobble to Last.fm, you need to obtain an API Key and Shared Secret from Last.fm and configure them in your Audiovault instance.

### Step 1: Get Last.fm API Credentials

1.  **Log in** to your Last.fm account.
2.  Go to the **[Create an API Account](https://www.last.fm/api/account/create)** page.
3.  Fill in the form:
    - **Application Name**: `Audiovault` (or any name you prefer)
    - **Application Description**: `Self-hosted music server`
    - **Callback URL**: You can leave this blank or set it to your server URL (e.g., `http://localhost:2137/settings`). _Note: Audiovault handles the callback internally._
4.  Submit the form.
5.  You will be shown your **API Key** and **Shared Secret**. Copy these values.

### Step 2: Configure Audiovault

Add the API credentials to your `.env` file in the Audiovault root directory:

```bash
# Last.fm Integration
LASTFM_API_KEY=your_copied_api_key
LASTFM_API_SECRET=your_copied_shared_secret
```

### Step 3: Apply Changes

Restart the backend container to apply the changes:

```bash
docker compose restart backend
```

### Step 4: Connect Account

1.  Open the Audiovault web interface.
2.  Go to the **Recommendations** page (or Settings).
3.  Click the **Connect Last.fm** button.
4.  You will be redirected to Last.fm to approve the access.
5.  Once approved, you will be redirected back to Audiovault, and your account will be connected.

## Troubleshooting

- **"Last.fm authentication failed"**: Check if your `LASTFM_API_KEY` and `LASTFM_API_SECRET` are correct in the `.env` file and that you have restarted the backend.
- **Recommendations not showing**: Last.fm does not provide them. Connect [ListenBrainz](./LISTENBRAINZ_INTEGRATION.md).
