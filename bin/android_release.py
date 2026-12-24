#!/usr/bin/env python3
"""Build and sign the Android app in android/, into public/android/, so the deploy after it serves it.

android-publish.yml then puts the same files in a GitHub release, where installed apps look for updates
(android/updater), because they can't sign in to the web app.

android/release.json describes the app:
  name          of the APK, and of the signing key and its alias
  module        the folder in android/
  paths         what a new version comes from, for git
  version_base  added to the number of commits to those paths, to make the version. It must never go
                down: Android refuses an older version

Android only installs an update signed with the same key, so an app has one key, for good. It is kept in a
private R2 bucket. The first build of a new app makes it, and it is never made again while it exists.

Run it in the app's folder. Needs CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID, a JDK, the Android SDK and
the full git history. In GitHub Actions, GITHUB_REPOSITORY tells the app where its releases are. Only the
standard library.
"""

import base64
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

API = "https://api.cloudflare.com/client/v4"
BUCKET = "agentjpaz-tofu-state"
NO_SUCH_KEY = 10007  # R2's error code for an object that isn't there


@dataclass(frozen=True)
class App:
    name: str
    module: str
    paths: tuple
    version_base: int

    @property
    def key(self):
        return f"{self.name}-android-signing-key.json"

    @property
    def variable(self):
        return self.name.upper().replace("-", "_")


class ReleaseError(Exception):
    """Something that must stop the run, with a message for the person reading it."""


def load(root):
    app = json.loads((root / "android/release.json").read_text())
    return App(app["name"], app["module"], tuple(app["paths"]), app["version_base"])


def http(method, url, headers, body=None):
    request = urllib.request.Request(url, data=body, method=method, headers={"User-Agent": "android-release", **headers})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()
    except (urllib.error.URLError, TimeoutError) as error:
        return 0, str(error).encode()


def stored(method, app, env, body=None):
    url = f"{API}/accounts/{env['CLOUDFLARE_ACCOUNT_ID']}/r2/buckets/{BUCKET}/objects/{app.key}"
    headers = {"Authorization": f"Bearer {env['CLOUDFLARE_API_TOKEN']}", "Content-Type": "application/octet-stream"}
    return http(method, url, headers, body)


def read_key(app, env):
    """The signing key, or None only if R2 says there is none. Any doubt is an error: replacing
    the key would stop every installed app from updating."""
    status, body = stored("GET", app, env)
    if status == 200:
        return json.loads(body)
    try:
        codes = [error["code"] for error in json.loads(body)["errors"]]
    except (ValueError, KeyError, TypeError):
        codes = []
    if status == 404 and codes == [NO_SUCH_KEY]:
        return None
    raise ReleaseError(f"Can't tell whether the {app.name} signing key exists: R2 answered {status}, codes {codes}")


def make_key(app, env):
    password = secrets.token_urlsafe(32)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "key.p12"
        subprocess.run(
            ["keytool", "-genkeypair", "-keystore", str(path), "-storetype", "PKCS12", "-alias", app.name,
             "-keyalg", "RSA", "-keysize", "4096", "-validity", "36500", "-dname", f"CN={app.name}",
             "-storepass:env", "KEY_PASSWORD"],
            env={**without_credentials(env), "KEY_PASSWORD": password}, check=True)
        key = {"keystore": base64.b64encode(path.read_bytes()).decode(), "password": password}
    status, _ = stored("PUT", app, env, json.dumps(key).encode())
    if status != 200:
        raise ReleaseError(f"R2 answered {status} when saving the new signing key")
    # Sign only with what was really saved.
    if read_key(app, env) != key:
        raise ReleaseError("The signing key read back from R2 isn't the one that was saved")
    print(f"Made the {app.name} signing key")
    return key


def without_credentials(env):
    """The build and its plugins don't get to see the token."""
    return {name: value for name, value in env.items() if not name.startswith("CLOUDFLARE_")}


def version(app, root):
    """Goes up with each commit to the app's files, and stays the same for every other deploy."""
    def git(*args):
        return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()
    if git("rev-parse", "--is-shallow-repository") != "false":
        raise ReleaseError("The version needs the full git history (fetch-depth: 0)")
    return app.version_base + int(git("rev-list", "--count", "HEAD", "--", *app.paths))


def updates(env):
    """Where the app looks for new versions, for android/updater/build.gradle."""
    repository = env.get("GITHUB_REPOSITORY")
    return {"ANDROID_UPDATES": f"https://github.com/{repository}/releases"} if repository else {}


def build(app, env, root):
    site = root / "public"
    if not site.is_dir():
        raise ReleaseError("public/ doesn't exist, so there is nowhere to put the app")
    number = version(app, root)
    key = read_key(app, env) or make_key(app, env)
    with tempfile.TemporaryDirectory() as folder:
        keystore = Path(folder) / "key.p12"
        keystore.write_bytes(base64.b64decode(key["keystore"]))
        code = subprocess.run(
            ["./gradlew", "--no-daemon", f":{app.module}:assembleRelease"], cwd=root / "android", check=False,
            env={**without_credentials(env), **updates(env), f"{app.variable}_KEYSTORE": str(keystore),
                 f"{app.variable}_KEYSTORE_PASSWORD": key["password"], f"{app.variable}_VERSION": str(number)}).returncode
    if code:
        raise ReleaseError(f"The {app.name} Android build failed")
    apk = root / f"android/{app.module}/build/outputs/apk/release/{app.module}-release.apk"
    if not apk.is_file():
        raise ReleaseError(f"The build made no signed {app.name} APK")
    out = site / "android"
    out.mkdir(exist_ok=True)
    shutil.copyfile(apk, out / f"{app.name}.apk")
    (out / "version.json").write_text(json.dumps({"version": number, "file": f"{app.name}.apk"}) + "\n")
    print(f"{app.name}: built version {number}, {apk.stat().st_size // 1024} KB")


def main(env=None, root=None):
    env = dict(os.environ) if env is None else env
    root = root or Path.cwd()
    try:
        for name in ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"):
            if not env.get(name):
                raise ReleaseError(f"{name} is not set")
        build(load(root), env, root)
    except ReleaseError as error:
        print(f"::error::{error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
