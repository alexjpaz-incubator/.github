#!/usr/bin/env bash
# Updates android/sample with android/updater on the emulator that is running, from releases served by this computer.
# Needs adb, a JDK, the Android SDK and python3.
set -euo pipefail
cd "$(dirname "$0")/../android"

app=com.agentjpaz.sample
job=1970300020
work=$(mktemp -d)
server=
trap '[ -z "$server" ] || kill "$server"; rm -rf "$work"' EXIT

for version in 1 2; do
  # 10.0.2.2 is this computer, as the emulator sees it.
  SAMPLE_VERSION=$version ANDROID_UPDATES=http://10.0.2.2:8765 ./gradlew --no-daemon -q :sample:assembleRelease
  cp sample/build/outputs/apk/release/sample-release.apk "$work/$version.apk"
done
mkdir -p "$work/site/latest/download" "$work/site/download/android-2"
echo '{"version": 2, "file": "sample.apk"}' > "$work/site/latest/download/version.json"
cp "$work/2.apk" "$work/site/download/android-2/sample.apk"
python3 -m http.server 8765 -d "$work/site" > "$work/server.log" 2>&1 &
server=$!

sdk=$(adb shell getprop ro.build.version.sdk | tr -d '\r')
installed() { adb shell dumpsys package "$app" | sed -n 's/.*versionCode=\([0-9]*\).*/\1/p' | head -1; }
fail() { echo "FAILED (Android API $sdk): $1"; adb logcat -d -s Updater PackageInstaller PackageInstallerSession JobScheduler AndroidRuntime | tail -60; cat "$work/server.log"; exit 1; }
wait_for() { for _ in $(seq 40); do if "$@"; then return 0; fi; sleep 1; done; return 1; }
is_version() { [ "$(installed)" = "$1" ]; }
asks() { adb shell dumpsys notification --noredact | grep -q 'Update Sample'; }
look() { adb shell cmd jobscheduler run -f "$app" "$job"; }
fresh() {
  adb uninstall "$app" > /dev/null 2>&1 || true
  adb install "$work/1.apk"
  if [ "$sdk" -ge 33 ]; then adb shell pm grant "$app" android.permission.POST_NOTIFICATIONS; fi
}
open_app() { adb shell am start -W -n "$app/.MainActivity" > /dev/null; sleep 3; }
leave_app() { adb shell input keyevent KEYCODE_HOME; sleep 3; adb shell am kill "$app"; sleep 1; }

echo "== Without the permission, a notification asks"
fresh
open_app
leave_app
look
wait_for asks || fail "no notification"
is_version 1 || fail "installed without asking"

echo "== Not while the app is open"
fresh
adb shell appops set "$app" REQUEST_INSTALL_PACKAGES allow
open_app
look
sleep 10
is_version 1 || fail "updated an app that was open"

if [ "$sdk" -ge 31 ]; then
  echo "== With the permission, it installs by itself"
  leave_app
  look
  wait_for is_version 2 || fail "not updated"
  echo "== The new version goes on looking"
  looks_again() { adb shell dumpsys jobscheduler "$app" | grep -q "$job"; }
  wait_for looks_again || fail "the new version has no job"
  echo "== On request, it installs while the app is open"
  sleep 35 # Android wants a tap for a second silent update within half a minute
  fresh
  adb shell appops set "$app" REQUEST_INSTALL_PACKAGES allow
  adb shell am start -W -n "$app/.MainActivity" --ez now true > /dev/null
  wait_for is_version 2 || fail "not updated on request"
fi
echo "Passed on Android API $sdk"
