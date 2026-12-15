<div align="center">
  <img src="web/public/sidknows.svg" width="88" height="88" alt="SidKnows logo">
  <h1>YTThing</h1>
  <p>Review, organize, and clean up your YouTube subscriptions from one local dashboard.</p>
  <p><strong>Powered by <a href="https://github.com/thississid">SidKnows</a></strong></p>
  <p>
    <a href="#demo-preview">See the demo</a> ·
    <a href="#get-started">Run it locally</a> ·
    <a href="#connect-youtube">Connect YouTube</a> ·
    <a href="#unsubscribe-in-bulk">Unsubscribe in bulk</a> ·
    <a href="#contribute">Contribute</a>
  </p>
</div>

## Demo preview

These screenshots use the built-in sample library. [Run the interactive demo locally](#get-started) to try the same flow.

### Dashboard

See activity, subscription totals, and the channel library in one view.

[![YTThing demo dashboard with subscription totals, activity charts, and the channel table](docs/screenshots/dashboard.jpg)](docs/screenshots/dashboard.jpg)

### Review a bulk unsubscribe

Select channels, check the quota estimate, and remove items from the selection. **Finish dry run** exits the preview without making changes.

[![Bulk unsubscribe review dialog showing selected demo channels, estimated quota, and confirmation controls](docs/screenshots/bulk-review.jpg)](docs/screenshots/bulk-review.jpg)

### Check the results

The operation details show per-channel outcomes, the backup exports, and the option to re-subscribe. [Read the full unsubscribe walkthrough](#unsubscribe-in-bulk).

[![Completed demo unsubscribe with success counts, backup exports, and a re-subscribe button](docs/screenshots/bulk-results.jpg)](docs/screenshots/bulk-results.jpg)

## Get started

The demo offers 24 sample channels, including older uploads and unavailable channels. You can try the full cleanup and recovery flow without an account or Google credentials. Your demo and live libraries use separate databases.

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Node.js 24 LTS](https://nodejs.org/), then run:

```sh
git clone https://github.com/thississid/YTThing.git
cd YTThing
make demo
```

Open [YTThing on localhost](http://127.0.0.1:8000). Stop the server with **Ctrl+C**. SQLite keeps your changes between runs.

## What you can do

| Section | What you can do |
| --- | --- |
| **Overview** | See subscription totals, activity, uncategorized and selected channels, and completed removals. Explore activity, category, subscription age, recommendation, and cleanup charts. |
| **All Subscriptions** | Search names, descriptions, and IDs. Filter by category, activity, subscriber count, subscription date, latest public upload, or recommendation. Sort columns, choose which ones are visible, and switch between table and grid views. |
| **Categories** | Browse suggested topics, create custom categories, and change any channel’s category from its details. Rename or delete your custom categories. |
| **Cleanup Recommendations** | Review **Keep**, **Review**, **Unsubscribe Candidate**, and **Unclassified** suggestions. Open a channel to see the reasons behind its recommendation. |
| **Unsubscribe History** | Follow progress, cancel pending work, and retry eligible failures from a previous operation. |
| **Backups** | See the snapshot saved before each removal. Export as CSV or JSON, or explicitly confirm re-subscribing to selected channels. |
| **Settings** | Choose 3-, 6-, 12-, or 24-month inactivity thresholds, set category preferences, refresh metadata, sign out, or revoke access and clear the account’s local data. |

The app remembers your theme, filters, and layout in your browser. Recommendations use public upload dates, overlapping title terms, subscription age, categories, and your preferences. An inactive channel alone is a reason to review. Suggestions never run cleanup on your behalf.

## Import local watch history

1. In Google Takeout, select **YouTube and YouTube Music**, include **History**, and choose **JSON** for the history format.
2. In YTThing, open **Settings → Import watch history**, choose the downloaded ZIP, and select **Import watch history**.
3. Review the counts. **New** is the number of watches added. **Duplicate** counts repeated entries with the same video ID and timestamp. **Unmatched** counts distinct watches in the import that could not be matched to a current subscription, including any duplicates without a match. Repeat views at different times are kept.
4. Open **All Subscriptions** and compare **Last watched (from import)** with **Last public upload (YouTube)**. **Unknown** means there is no reliable watch match in your imported data.

The app matches only explicit YouTube channel IDs. It processes the archive locally, discards its temporary copy, and stores only video IDs, timestamps, and channel matches in the active account’s SQLite database. This feature has no effect on recommendations or cleanup. The ZIP limit is 512 MiB and the combined watch-history JSON limit is 32 MiB. For larger exports, you can make a smaller ZIP containing the history JSON.

## Unsubscribe in bulk

1. Open **All Subscriptions** or **Cleanup Recommendations** and filter the list.
2. Select channels individually, or click **Select all filtered** to include matches across every page.
3. Click **Review selection**. Remove anything you want to keep and check the quota estimate. A batch of 20 removals costs about 1,000 units before retries.
4. Choose **Finish dry run** to leave your subscriptions untouched, or **Confirm unsubscribe** to start the operation. YTThing saves a local snapshot before making the first request.
5. Follow the progress bar. **Cancel pending** stops the rest of the batch. Requests already sent to YouTube can still finish.
6. Open **Unsubscribe History** for results or a retry. Open **Backups** to export the original channel IDs, names, subscription dates, URLs, statuses, and recorded removal times.

**Re-subscribing** requires confirmation. YouTube assigns a new subscription date and may reset notification settings.

## Connect YouTube

You’ll need a Google Cloud project and an OAuth client created for your copy of YTThing.

1. Create a project in the [Google Cloud Console](https://console.cloud.google.com/) and enable **YouTube Data API v3**.
2. Under **Google Auth Platform → Branding**, enter the app name and required contact details. Leave the public homepage, privacy policy, terms, and authorized domains fields blank for local testing.
3. Under **Audience**, keep the external app in **Testing** and add your Google account under **Test users**.
4. Under **Data Access**, configure `https://www.googleapis.com/auth/youtube.force-ssl`. This scope allows the official API calls used for reading and changing subscriptions.
5. Under **Clients**, create a **Web application** client. Add the exact URL below under **Authorized redirect URIs**. Match the scheme, IP address, port, and path, including the absence of a trailing slash.

   ```text
   http://127.0.0.1:8000/api/oauth/callback
   ```

6. Copy `.env.example` to `.env`. Set `DEMO_MODE=false` and fill in `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`. Keep the file local and run `chmod 600 .env`.
7. Stop the demo and run `make start`. Open the dashboard, choose **Connect Google account**, approve access, then click **Sync subscriptions**. Connect another account from the account menu when you need to switch libraries.

The first sync can take several minutes for a large library because the app checks public upload dates channel by channel. Incremental sync reuses metadata checked in the last seven days. Google’s external Testing mode can expire refresh tokens after seven days, in which case you can reconnect. [Google OAuth setup and redirect rules](https://developers.google.com/identity/protocols/oauth2/web-server)

### Quota

YouTube charges one unit for each read call used here and 50 units for each unsubscribe or re-subscribe write. The default Google project budget for these methods is 10,000 units per day, resetting at midnight Pacific time. The app gives a local estimate, including attempts made by this installation. Check Google Cloud for the usage shared by all clients on your project. [YouTube API quota calculator](https://developers.google.com/youtube/data/determine_quota_cost)

## Local storage and architecture

- **Frontend** uses React, TypeScript, Vite, and Tailwind. FastAPI serves the production build on the same loopback origin.
- **SQLite** stores subscriptions, categories, local sessions, preferences, quota estimates, and operation snapshots. Database migrations run at startup. The live database is `data/live.sqlite` and the demo database is `data/demo.sqlite`. Both are Git-ignored.
- **Sync** reads all subscription pages, checks channel metadata, and saves checkpoints as it goes. The app removes old cached entries only after it reads a complete subscription list.
- **Auth** uses Google OAuth with PKCE, state verification, and HTTP-only cookies. Tokens live in the system credential store, typically macOS Keychain. Signing out closes the local session. Revoking access also clears that account’s local data.
- **Cleanup** uses the official subscription IDs, runs in a background worker, and stores item-level results. It limits request rates, backs off on transient errors, and stops when quota runs out.

The app can show public upload dates and subscriber counts when YouTube provides them. It has no access to personal watch history, and the subscription growth chart covers channels still in your library. Live use is designed for a local, single-user installation.

When the server runs, open [interactive API docs](http://127.0.0.1:8000/docs) or the [OpenAPI schema](http://127.0.0.1:8000/openapi.json).

## Contribute

Open an [issue](https://github.com/thississid/YTThing/issues) for bugs or ideas. Include the steps to reproduce and whether you used the demo or live mode. Leave out credentials, cookies, database files, and real channel lists.

```sh
uv sync --locked
npm --prefix web ci
make check
```

The checks run Ruff, pytest, ESLint, TypeScript, Vitest, and the production build. Tests use demo or mocked requests. See [AGENTS.md](AGENTS.md) for project conventions and [LICENSE](LICENSE) for the MIT license.
