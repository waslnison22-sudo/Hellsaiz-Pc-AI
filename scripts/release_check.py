"""Release consistency: version files, CHANGELOG and git tag must agree."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def read_version() -> str:
    text = (REPO / "src" / "hellsaiz_pc_ai" / "version.py").read_text(encoding="utf-8")
    match = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', text)
    if not match:
        raise SystemExit("APP_VERSION not found in version.py")
    return match.group(1)


def pyproject_version() -> str:
    text = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    if not match:
        raise SystemExit("version not found in pyproject.toml")
    return match.group(1)


def changelog_has(version: str) -> bool:
    text = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    return f"## {version} " in text or f"## {version}\n" in text


def git_latest_tag() -> str | None:
    try:
        result = subprocess.run(
            ["git", "describe", "--tags", "--abbrev=0"],
            cwd=REPO,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip().lstrip("v")


def main() -> int:
    version = read_version()
    problems: list[str] = []
    if pyproject_version() != version:
        problems.append(f"pyproject.toml says {pyproject_version()}, version.py says {version}")
    if not changelog_has(version):
        problems.append(f"CHANGELOG.md has no entry for {version}")
    tag = git_latest_tag()
    if tag and tag != version:
        problems.append(f"latest git tag is v{tag}, but the code says {version}")

    if problems:
        print("release check FAILED:")
        for problem in problems:
            print(" -", problem)
        return 1
    print(f"release check OK: {version}" + (f" (tag v{tag})" if tag else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
