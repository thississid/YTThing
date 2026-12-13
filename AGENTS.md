# Working on YTThing

- Use uv for Python and npm for the frontend. Run `make check` before handing over changes.
- Test cleanup through the demo database or mocked HTTP. Automated tests must never send YouTube write requests.
- Keep all real OAuth tokens in the system Keychain and never log credentials.
- Maintain explicit confirmation and persisted backup snapshots before removing subscriptions.
