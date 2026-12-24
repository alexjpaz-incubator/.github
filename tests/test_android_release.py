"""bin/android_release.py with a fake R2, a fake keytool and a fake Gradle. No network, no Android."""

import json
import subprocess
from pathlib import Path

import android_release as ar
import pytest

ENV = {"CLOUDFLARE_API_TOKEN": "secret", "CLOUDFLARE_ACCOUNT_ID": "acc", "PATH": "/usr/bin:/bin"}
MISSING = (404, json.dumps({"errors": [{"code": 10007, "message": "The specified key does not exist."}]}).encode())
APP = {"name": "my-app", "module": "app", "paths": ["android"], "version_base": 100}
real_run = subprocess.run


class Fake:
    def __init__(self, root):
        self.root = root
        self.objects = {}
        self.answer = None
        self.puts = 0
        self.keys_made = 0
        self.gradle_env = None

    def http(self, method, url, headers, body=None):
        assert url.startswith(ar.API)
        if self.answer:
            return self.answer
        if method == "PUT":
            self.puts += 1
            self.objects[url] = body
            return 200, b"{}"
        return (200, self.objects[url]) if url in self.objects else MISSING

    def run(self, command, **options):
        if command[0] == "git":
            return real_run(command, **options)
        assert "CLOUDFLARE_API_TOKEN" not in options["env"]
        if command[0] == "keytool":
            self.keys_made += 1
            Path(command[command.index("-keystore") + 1]).write_bytes(b"key %d" % self.keys_made)
        else:
            self.gradle_env = options["env"]
            self.signed_with = Path(options["env"]["MY_APP_KEYSTORE"]).read_bytes()
            apk = self.root / "android/app/build/outputs/apk/release/app-release.apk"
            apk.parent.mkdir(parents=True, exist_ok=True)
            apk.write_bytes(b"apk")
        return type("Done", (), {"returncode": 0})


@pytest.fixture
def fake(tmp_path, monkeypatch):
    fake = Fake(tmp_path)
    (tmp_path / "android").mkdir()
    (tmp_path / "public").mkdir()
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
    real_run([*git, "init", "-q"], cwd=tmp_path, check=True)
    for name, text in (("android/release.json", json.dumps(APP)), ("android/two", "x"), ("other", "x")):
        (tmp_path / name).write_text(text)
        real_run([*git, "add", "."], cwd=tmp_path, check=True)
        real_run([*git, "commit", "-qm", name], cwd=tmp_path, check=True)
    monkeypatch.setattr(ar, "http", fake.http)
    monkeypatch.setattr(ar.subprocess, "run", fake.run)
    return fake


def test_the_first_build_makes_the_key_and_later_ones_reuse_it(fake):
    assert ar.main(ENV, fake.root) == 0
    assert ar.main(ENV, fake.root) == 0
    assert (fake.keys_made, fake.puts, fake.signed_with) == (1, 1, b"key 1")


def test_serves_the_apk_with_a_version_that_counts_its_commits_from_the_base(fake):
    assert ar.main(ENV, fake.root) == 0
    out = fake.root / "public/android"
    assert (out / "my-app.apk").read_bytes() == b"apk"
    assert json.loads((out / "version.json").read_text()) == {"version": 102, "file": "my-app.apk"}
    assert fake.gradle_env["MY_APP_VERSION"] == "102"


@pytest.mark.parametrize("answer", [
    (0, b"timed out"), (500, b"oops"), (403, b'{"errors":[{"code":10000}]}'),
    (404, b"not json"), (404, b'{"errors":[{"code":10006}]}'),
])
def test_never_replaces_the_key_when_it_cannot_tell(fake, answer):
    fake.answer = answer
    assert ar.main(ENV, fake.root) == 1
    assert fake.keys_made == 0


def test_tells_the_app_where_its_releases_are(fake):
    assert ar.main({**ENV, "GITHUB_REPOSITORY": "owner/my-app"}, fake.root) == 0
    assert fake.gradle_env["ANDROID_UPDATES"] == "https://github.com/owner/my-app/releases"
    assert ar.main(ENV, fake.root) == 0
    assert "ANDROID_UPDATES" not in fake.gradle_env


def test_stops_without_credentials(fake):
    assert ar.main({}, fake.root) == 1
    assert fake.keys_made == 0
