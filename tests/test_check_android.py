"""bin/check_android.py on a made-up app."""

import json
import shutil

import check_android as ca
import pytest

FILES = {
    "android/release.json": json.dumps({"module": "app"}),
    "android/settings.gradle": "include ':app', ':updater'",
    "android/app/build.gradle": "implementation project(':updater')",
    ".github/workflows/app.yml": "uses: x/.github/.github/workflows/android-publish.yml@main",
}


@pytest.fixture
def app(tmp_path):
    for name, text in FILES.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    shutil.copytree(ca.SHARED, tmp_path / "android/updater", ignore=shutil.ignore_patterns("build"))
    return tmp_path


def test_an_app_with_the_updater_passes(app, capsys):
    assert ca.main(app) == 0
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("name", [*list(FILES)[1:], "android/updater/build.gradle"])
def test_stops_when_a_part_is_missing(app, capsys, name):
    (app / name).unlink()
    assert ca.main(app) == 1
    assert name in capsys.readouterr().out


def test_an_old_copy_is_only_a_warning(app, capsys):
    (app / "android/updater/build.gradle").write_text("old")
    (app / "android/updater/extra").write_text("")
    assert ca.main(app) == 0
    assert "build.gradle, extra" in capsys.readouterr().out
