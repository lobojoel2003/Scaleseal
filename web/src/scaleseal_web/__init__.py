"""Scaleseal web app."""

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _dist_version

try:
    __version__ = _dist_version("scaleseal-web")
except PackageNotFoundError:  # pragma: no cover - running from a source checkout
    __version__ = "0.0.0+source"

__all__ = ["__version__"]
