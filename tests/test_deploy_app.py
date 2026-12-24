"""bin/deploy_app.py with a fake Cloudflare and a fake npm. No network, no Node."""

import json

import deploy_app as da
import pytest

ENV = {"CLOUDFLARE_API_TOKEN": "secret", "CLOUDFLARE_ACCOUNT_ID": "acc", "PATH": "/bin"}
SIGN_IN = (302, {"Location": "https://team.cloudflareaccess.com/cdn-cgi/access/login"}, b"")


class Fake:
    def __init__(self):
        self.site = [SIGN_IN]
        self.worker = {"subdomain": {"enabled": True, "url": "app.x.workers.dev"}}
        self.npm = []
        self.fails = False
        self.asked = []

    def http(self, url, headers=None):
        self.asked.append(url)
        if not url.startswith(da.API):
            assert headers is None  # the token must not leave Cloudflare's API
            return self.site.pop(0) if len(self.site) > 1 else self.site[0]
        if self.worker is None:
            return 404, {}, b"{}"
        return 200, {}, json.dumps({"result": self.worker}).encode()

    def run(self, command, **options):
        self.npm.append(command)
        return type("Done", (), {"returncode": int(self.fails)})


@pytest.fixture
def fake(monkeypatch):
    fake = Fake()
    monkeypatch.setattr(da, "http", fake.http)
    monkeypatch.setattr(da.subprocess, "run", fake.run)
    monkeypatch.setattr(da.time, "sleep", lambda _: None)
    return fake


@pytest.fixture
def app(tmp_path):
    (tmp_path / "wrangler.jsonc").write_text('{\n  // The app\n  "name": "my-app",\n  "d1": [{ "name": "other" }]\n}')
    return tmp_path


def test_deploys_the_worker_named_in_its_config(fake, app, capsys):
    assert da.main(ENV, app) == 0
    assert fake.npm == [["npm", "run", "deploy"]]
    assert fake.asked[0].endswith("/accounts/acc/workers/workers/my-app")
    assert "asks for sign-in" in capsys.readouterr().out


def test_no_deploy_before_the_worker_is_private(fake, app, capsys):
    fake.worker = None
    assert da.main(ENV, app) == 1
    assert fake.npm == []
    assert "has no Worker yet" in capsys.readouterr().out


def test_failed_deploy_stops(fake, app):
    fake.fails = True
    assert da.main(ENV, app) == 1


@pytest.mark.parametrize("answer", [(200, {}, b"hi"), (302, {"Location": "https://example.com/"}, b"")])
def test_public_app_fails_at_once(fake, app, answer):
    fake.site = [answer, SIGN_IN]
    assert da.main(ENV, app) == 1


def test_new_address_gets_time_to_answer(fake, app):
    fake.site = [(0, {}, b""), (404, {}, b""), SIGN_IN]
    assert da.main(ENV, app) == 0


def test_missing_token_is_named(fake, app, capsys):
    assert da.main({}, app) == 1
    assert "CLOUDFLARE_API_TOKEN is not set" in capsys.readouterr().out
