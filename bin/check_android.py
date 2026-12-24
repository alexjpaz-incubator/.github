#!/usr/bin/env python3
"""Check that the Android app in the current folder updates itself (README, "Android apps update themselves")."""

import filecmp
import json
import sys
from pathlib import Path

SHARED = Path(__file__).resolve().parent.parent / "android/updater"


def problems(root):
    """What is missing, each as one line."""
    module = json.loads((root / "android/release.json").read_text())["module"]
    needs = [
        ("android/updater/build.gradle", "", "copy android/updater from alexjpaz-incubator/.github"),
        ("android/settings.gradle", "':updater'", "add include ':updater'"),
        (f"android/{module}/build.gradle", "project(':updater')", "add implementation project(':updater')"),
        (".github/workflows/app.yml", "/android-publish.yml@", "add the publish job"),
    ]
    return [f"{path}: {fix}" for path, text, fix in needs
            if not (root / path).is_file() or text not in (root / path).read_text()]


def outdated(root, shared=SHARED):
    """The updater's files that aren't the shared ones."""
    copy = root / "android/updater"

    def files(folder):
        return {path.relative_to(folder) for path in folder.rglob("*")
                if path.is_file() and path.relative_to(folder).parts[0] != "build"}
    return sorted(str(name) for name in files(copy) | files(shared)
                  if not ((copy / name).is_file() and (shared / name).is_file()
                          and filecmp.cmp(copy / name, shared / name, shallow=False)))


def main(root=None):
    root = root or Path.cwd()
    found = problems(root)
    for problem in found:
        print(f"::error::This Android app wouldn't update itself. {problem}")
    if found:
        return 1
    if old := outdated(root):
        print(f"::warning::android/updater isn't the shared one, copy it again: {', '.join(old)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
