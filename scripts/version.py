#!/usr/bin/env python3
"""Keep Scaleseal's version numbers in one place.

The VERSION file at the repository root is the single source of truth.
Both Python packages, the web app's pin on the pipeline, and CHANGELOG.md
must agree with it; CI runs ``check`` on every push and ``check --tag`` on
every release tag.

    python scripts/version.py show
    python scripts/version.py check [--tag v1.2.3]
    python scripts/version.py bump 1.2.3        # or: major | minor | patch
    python scripts/version.py notes 1.2.3       # print that version's changelog section
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION_FILE = ROOT / "VERSION"
CHANGELOG = ROOT / "CHANGELOG.md"
PYPROJECTS = [ROOT / "pipeline" / "pyproject.toml", ROOT / "web" / "pyproject.toml"]
PIN = ROOT / "web" / "pyproject.toml"
SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z.-]+))?$")
PROJECT_VERSION = re.compile(r'^version = "([^"]+)"$', re.M)
PIPELINE_PIN = re.compile(r'"scaleseal-pipeline==([^"]+)"')


def current() -> str:
    return VERSION_FILE.read_text(encoding="utf-8").strip()


def changelog_section(version: str) -> str | None:
    text = CHANGELOG.read_text(encoding="utf-8")
    match = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)", text, re.M | re.S)
    if not match:
        return None
    body = re.sub(r"^\[[^\]]+\]: .*$", "", match.group(1), flags=re.M)
    return body.strip()


def check(tag: str | None) -> list[str]:
    version = current()
    problems: list[str] = []
    if not SEMVER.match(version):
        problems.append(f"VERSION {version!r} is not semantic versioning (MAJOR.MINOR.PATCH)")
    for path in PYPROJECTS:
        found = PROJECT_VERSION.search(path.read_text(encoding="utf-8"))
        if not found or found.group(1) != version:
            problems.append(
                f"{path.relative_to(ROOT)} has version {found.group(1) if found else None!r}, VERSION has {version!r}"
            )
    pin = PIPELINE_PIN.search(PIN.read_text(encoding="utf-8"))
    if not pin or pin.group(1) != version:
        problems.append(f"web depends on scaleseal-pipeline=={pin.group(1) if pin else '?'}, expected =={version}")
    if changelog_section(version) is None:
        problems.append(f"CHANGELOG.md has no '## [{version}]' section")
    if tag is not None and tag.removeprefix("refs/tags/") != f"v{version}":
        problems.append(f"tag {tag!r} does not match VERSION v{version}")
    return problems


def bump(target: str) -> str:
    old = current()
    major, minor, patch = (int(p) for p in SEMVER.match(old).groups()[:3])  # type: ignore[union-attr]
    new = {
        "major": f"{major + 1}.0.0",
        "minor": f"{major}.{minor + 1}.0",
        "patch": f"{major}.{minor}.{patch + 1}",
    }.get(target, target)
    if not SEMVER.match(new):
        raise SystemExit(f"not a version: {new}")
    VERSION_FILE.write_text(new + "\n", encoding="utf-8")
    for path in PYPROJECTS:
        text = PROJECT_VERSION.sub(f'version = "{new}"', path.read_text(encoding="utf-8"), count=1)
        text = PIPELINE_PIN.sub(f'"scaleseal-pipeline=={new}"', text)
        path.write_text(text, encoding="utf-8")
    log = CHANGELOG.read_text(encoding="utf-8")
    today = dt.date.today().isoformat()
    if f"## [{new}]" not in log:
        log = log.replace("## [Unreleased]", f"## [Unreleased]\n\n## [{new}] - {today}", 1)
        repo = "https://github.com/lobojoel2003/Scaleseal"
        log = re.sub(
            r"^\[Unreleased\]: .*$",
            f"[Unreleased]: {repo}/compare/v{new}...HEAD\n[{new}]: {repo}/compare/v{old}...v{new}",
            log,
            count=1,
            flags=re.M,
        )
        CHANGELOG.write_text(log, encoding="utf-8")
    return new


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("show")
    p = sub.add_parser("check")
    p.add_argument("--tag")
    p = sub.add_parser("bump")
    p.add_argument("target", help="major, minor, patch or an explicit version")
    p = sub.add_parser("notes")
    p.add_argument("version", nargs="?")
    args = parser.parse_args()

    if args.command == "show":
        print(current())
    elif args.command == "check":
        problems = check(args.tag)
        for problem in problems:
            print(f"::error::{problem}" if "GITHUB_ACTIONS" in __import__("os").environ else f"error: {problem}")
        if problems:
            return 1
        print(f"version {current()} is consistent" + (f" with tag {args.tag}" if args.tag else ""))
    elif args.command == "bump":
        print(bump(args.target))
    elif args.command == "notes":
        section = changelog_section((args.version or current()).removeprefix("v"))
        if section is None:
            print("no changelog section found", file=sys.stderr)
            return 1
        print(section)
    return 0


if __name__ == "__main__":
    sys.exit(main())
