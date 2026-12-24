# Shared by the incubator's apps

Each app has its own repo in this organization. This one holds what they share:

| Path | What |
|---|---|
| `.github/workflows/app.yml` | tests a pull request, and deploys `main` to Cloudflare Workers |
| `bin/deploy_app.py` | deploys, then checks that the app asks for sign-in |
| `bin/android_release.py` | builds and signs an app's Android app, if it has one |

An app calls it from its own `.github/workflows/app.yml`:

```yaml
name: app
on:
  pull_request:
  push: { branches: [main] }
  workflow_dispatch:
permissions: { contents: read }
jobs:
  app:
    uses: alexjpaz-incubator/.github/.github/workflows/app.yml@main
    secrets: inherit
```

The app needs `package.json` with `test` and `deploy` scripts, `package-lock.json`, and `wrangler.jsonc`. With an
Android app, also `android/release.json` (see `bin/android_release.py`).

`CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` are organization secrets. Pull requests never get to use them. A new
app's Worker and its sign-in are made first, outside these repos; without them the deploy stops.

`python3 -m pytest` runs the tests.
