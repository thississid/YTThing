# YTThing

YTThing is a local subscription manager for YouTube. It uses the official YouTube Data API v3 for syncing channels, unsubscribing, and re-subscribing. The demo uses a separate SQLite database and is fully usable without Google credentials.

## Start the demo

On macOS, install the tools with `brew install uv node` if needed. Then run:

```sh
make demo
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). To try cleanup, select channels, open **Review selection**, and choose **Finish dry run** or **Confirm unsubscribe**. **Backups** shows the saved snapshot and offers re-subscribe. Re-subscribing assigns a new subscription date and may reset notification preferences.

## Connect your Google account

1. Create a new project in [Google Cloud Console](https://console.cloud.google.com/).
2. Under **APIs & Services**, enable **YouTube Data API v3**.
3. In **Google Auth Platform**, complete **Branding** and choose your audience. For an external app in testing, add your Google account under **Audience → Test users**. Leave the public homepage, privacy policy, and terms links blank for this local test setup.
4. Under **Data Access**, configure `https://www.googleapis.com/auth/youtube.force-ssl`. This scope supports listing your own subscriptions and making explicitly confirmed subscription changes.
5. In **Clients**, create a **Web application** OAuth client. Add `http://127.0.0.1:8000/api/oauth/callback` under **Authorized redirect URIs**. Google allows the loopback IP for this callback. Leave **Branding → Authorized domains** empty for this local setup.
6. Copy `.env.example` to `.env`, set `DEMO_MODE=false`, and fill `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`. Keep `.env` local and restrict access with `chmod 600 .env`.
7. Stop any demo on port 8000. Run `make start`, open the local dashboard, choose **Connect Google account**, then **Sync subscriptions**.

Access tokens refresh automatically via Keychain-stored credentials. External apps in Google’s Testing status typically get refresh tokens that expire after seven days for this scope. If access expires, connect the account again. Each read call used here costs one unit and each subscription insert/delete costs 50 units. The app counts attempts against a configurable local budget, while Google Cloud tracks actual project usage across clients. Quota resets at midnight Pacific time. Start with an incremental sync to reuse fresh channel metadata. [Google OAuth guide](https://developers.google.com/identity/protocols/oauth2/web-server) · [YouTube quota calculator](https://developers.google.com/youtube/data/determine_quota_cost)

## Architecture and API

React and Tailwind compile to static assets served by FastAPI on the same loopback origin. SQLite stores subscription metadata, browser sessions, account preferences, quota usage, and operation snapshots. Migrations run at startup using SQLite schema versions. The live database is separate from the demo database. The local files are `data/live.sqlite` and `data/demo.sqlite` under the project directory. Stopping or restarting the server keeps both files. Sync saves the subscription list and channel metadata in checkpoints, so an interrupted sync keeps its saved rows and can continue with an incremental sync. OAuth uses state verification, PKCE, HTTP-only cookies, and Keychain token storage. Write requests validate the local origin.

- `GET /api/session` and `GET /api/dashboard` expose local session and dashboard state.
- `GET /api/oauth/start` and `GET /api/oauth/callback` connect accounts.
- `POST /api/sync` reconciles all subscription IDs and enriches new or stale metadata. Use `?full=true` to refresh all metadata.
- `POST /api/cleanup/preview` is read-only. `POST /api/cleanup` requires explicit confirmation and a request nonce.
- `GET /api/jobs/{id}` shows progress. The `cancel`, `recover`, and `export` subroutes support pending cancellation, confirmed recovery, and backup downloads.
- [Interactive API docs](http://127.0.0.1:8000/docs) and [OpenAPI schema](http://127.0.0.1:8000/openapi.json) are available while the server runs.

Recommendations use category preferences, public upload dates, and matching title terms. Unknown upload dates remain unknown. The analytics trend is cumulative for current subscriptions. The app requires no LLM or personal watch history. Google authorization and re-subscribe behavior against a live account require real credentials to verify.

## Checks

Run `make check` after installing frontend dependencies with `npm --prefix web ci`. Integration tests exercise a temporary demo database and cannot make YouTube writes.
