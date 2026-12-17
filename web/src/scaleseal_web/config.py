"""Runtime settings, all from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from urllib.parse import urlparse

from . import __version__

DEFAULT_TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
DEFAULT_TILE_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'


def _env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    return value if value not in (None, "") else default


@dataclass(frozen=True)
class BuildInfo:
    version: str
    build_number: str | None = None
    git_sha: str | None = None
    build_date: str | None = None

    @property
    def short_sha(self) -> str | None:
        return self.git_sha[:7] if self.git_sha else None

    @property
    def label(self) -> str:
        parts = [f"v{self.version}"]
        if self.build_number:
            parts.append(f"build {self.build_number}")
        if self.short_sha:
            parts.append(self.short_sha)
        return " · ".join(parts)

    @property
    def semver(self) -> str:
        """SemVer with build metadata, e.g. ``1.0.0+build.42.0123456``."""
        meta = [p for p in (f"build.{self.build_number}" if self.build_number else None, self.short_sha) if p]
        return self.version + ("+" + ".".join(meta) if meta else "")

    def as_dict(self) -> dict[str, str | None]:
        return {
            "version": self.version,
            "build_number": self.build_number,
            "git_sha": self.git_sha,
            "build_date": self.build_date,
        }


@dataclass(frozen=True)
class Settings:
    database_url: str
    site_name: str = "Scaleseal"
    base_url: str = "http://localhost:8000"
    tile_url: str = DEFAULT_TILE_URL
    tile_attribution: str = DEFAULT_TILE_ATTRIBUTION
    source_url: str = "https://github.com/lobojoel2003/Scaleseal"
    pool_min: int = 1
    pool_max: int = 10
    build: BuildInfo = field(default_factory=lambda: BuildInfo(version=__version__))

    @property
    def tile_origin(self) -> str | None:
        if not self.tile_url:
            return None
        parsed = urlparse(self.tile_url.replace("{s}", "a"))
        host = parsed.netloc
        if "{s}." in self.tile_url:
            host = "*." + host.split(".", 1)[1]
        return f"{parsed.scheme}://{host}"

    @classmethod
    def from_env(cls) -> Settings:
        database_url = _env("SCALESEAL_DATABASE_URL") or _env("DATABASE_URL")
        if not database_url:
            raise RuntimeError("set SCALESEAL_DATABASE_URL")
        tile_url = os.environ.get("SCALESEAL_TILE_URL", DEFAULT_TILE_URL)
        return cls(
            database_url=database_url,
            site_name=_env("SCALESEAL_SITE_NAME", "Scaleseal") or "Scaleseal",
            base_url=(_env("SCALESEAL_BASE_URL", "http://localhost:8000") or "").rstrip("/"),
            tile_url=tile_url,
            tile_attribution=_env("SCALESEAL_TILE_ATTRIBUTION", DEFAULT_TILE_ATTRIBUTION) or "",
            source_url=_env("SCALESEAL_SOURCE_URL", "https://github.com/lobojoel2003/Scaleseal") or "",
            pool_min=int(_env("SCALESEAL_POOL_MIN", "1") or 1),
            pool_max=int(_env("SCALESEAL_POOL_MAX", "10") or 10),
            build=BuildInfo(
                version=_env("SCALESEAL_VERSION", __version__) or __version__,
                build_number=_env("SCALESEAL_BUILD_NUMBER"),
                git_sha=_env("SCALESEAL_GIT_SHA"),
                build_date=_env("SCALESEAL_BUILD_DATE"),
            ),
        )
