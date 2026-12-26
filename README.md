# Shared by the incubator's apps

Each app has its own repo in this organization. This one holds what they share:

| Path | What |
|---|---|
| `.github/workflows/app.yml` | tests a pull request, and deploys `main` to Cloudflare Workers |
| `.github/workflows/android-publish.yml` | puts a deployed Android app in a GitHub release, for the phones that have it |
| `android/updater` | what makes an Android app update itself |
| `bin/check_android.py` | stops an Android app that doesn't update itself |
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
Android app, also `android/release.json` (see `bin/android_release.py`) and the updater, below.

`CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` are organization secrets. Pull requests never get to use them. A new
app's Worker and its sign-in are made first, outside these repos; without them the deploy stops.

## Android apps update themselves

Every Android app here must (operator, 2026-12-24); the `android` check fails without it. Add this to a new one:

1. Copy `android/updater` to the app's `android/updater`, and add `include ':updater'` to its `settings.gradle`.
2. Add `implementation project(':updater')` to the app module's `build.gradle`. No code is needed. `targetSdk` must be
   recent, or Android asks each time.
3. Add this job to the app's `.github/workflows/app.yml`:

```yaml
  publish:
    needs: app
    if: github.ref == 'refs/heads/main' && github.event_name != 'pull_request'
    permissions: { contents: write }
    uses: alexjpaz-incubator/.github/.github/workflows/android-publish.yml@main
```

A merge that changes the app then makes a release `android-<version>`. Installed apps look there every 6 hours or so, and
about 10 minutes after they were used, never while they are open. The release is as public as the repo, so nothing private may be
in the APK. The first install is still by hand, from the web app.

The app asks once to be allowed to install apps (**Allow from this source**). From Android 12 updates then
install without a tap. On Android 10 and 11, or without that permission, a notification asks for a tap.

For a button in the app, `UpdateNow.check(context, state -> …)` looks right away and installs over the open app; it
answers `NEWEST`, `INSTALLING`, `FAILED`, or `OFF` in a build that has no releases to look at.

After changing `android/updater`, copy it to each app; until then their checks show a warning. `bin/try_updater.sh` updates a
tiny app (`android/sample`) on a running emulator, and `updater.yml` runs it on the oldest and newest Android here.

## Tests

`python3 -m pytest` runs the tests.
