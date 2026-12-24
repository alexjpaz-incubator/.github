#!/usr/bin/env python3
"""Deploy the Worker in the current folder with `npm run deploy`. Run `npm ci` first.

Its name is `name` in wrangler.jsonc. The Worker must exist already, with a sign-in in front of it (made
outside these repos), so an app is never open to everyone by accident. After the deploy, this checks that
a signed-out visitor still can't open it. Safe to run again.

Needs CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID and Node.js; otherwise only the standard library.
"""

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.cloudflare.com/client/v4"


class DeployError(Exception):
    """Something that must stop the run, with a message for the person reading it."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def http(url, headers=None):
    """GET. Return (status, headers, body); redirects and errors are returned, not followed."""
    request = urllib.request.Request(url, headers={"User-Agent": "deploy-app", **(headers or {})})
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=30) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read()
    except (urllib.error.URLError, TimeoutError) as error:
        return 0, {}, str(error).encode()


def app_name(folder):
    found = re.search(r'^\s*"name":\s*"([a-z0-9-]+)"', (folder / "wrangler.jsonc").read_text(), re.MULTILINE)
    if not found:
        raise DeployError("wrangler.jsonc has no name")
    return found[1]


def worker(name, env):
    """The Worker as Cloudflare has it, or None."""
    status, _, body = http(f"{API}/accounts/{env['CLOUDFLARE_ACCOUNT_ID']}/workers/workers/{name}",
                           {"Authorization": f"Bearer {env['CLOUDFLARE_API_TOKEN']}"})
    if status == 404:
        return None
    if status != 200:
        raise DeployError(f"{name}: Cloudflare answered {status} for the Worker")
    return json.loads(body)["result"]


def is_private(status, headers):
    """Sent to the Access sign-in, or refused."""
    return status in (401, 403) or (
        status in (302, 303, 307) and ".cloudflareaccess.com/" in headers.get("Location", ""))


def check_private(name, env, tries=6, wait=10):
    subdomain = (worker(name, env) or {}).get("subdomain") or {}
    if not (subdomain.get("enabled") and subdomain.get("url")):
        print(f"{name}: no workers.dev address to check")
        return
    url = subdomain["url"] if "://" in subdomain["url"] else f"https://{subdomain['url']}"
    # A new address takes a moment to answer. A page that opens is never given a second chance.
    for attempt in range(tries):
        status, headers, _ = http(url)
        if is_private(status, headers):
            print(f"{name}: live at {url}, and asks for sign-in")
            return
        if 200 <= status < 400:
            break
        if attempt < tries - 1:
            time.sleep(wait)
    raise DeployError(f"{name}: {url} answered {status}, not a sign-in. Check its Access app now")


def deploy(folder, env):
    name = app_name(folder)
    if worker(name, env) is None:
        raise DeployError(f"{name} has no Worker yet: make it with its sign-in first, so it is private")
    if subprocess.run(["npm", "run", "deploy"], cwd=folder, env=env, check=False).returncode:
        raise DeployError(f"{name}: npm run deploy failed")
    check_private(name, env)


def main(env=None, folder=None):
    env = dict(os.environ) if env is None else env
    try:
        for key in ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"):
            if not env.get(key):
                raise DeployError(f"{key} is not set")
        deploy(folder or Path.cwd(), env)
    except DeployError as error:
        print(f"::error::{error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
