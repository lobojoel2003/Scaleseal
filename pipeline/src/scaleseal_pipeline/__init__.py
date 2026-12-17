"""Scaleseal ingestion pipeline.

Collects weights-and-measures inspection results (price scanners, fuel
pumps, scales) from the places states and counties publish them, converts
them to one canonical record format, and loads them into PostGIS.
"""

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _dist_version

try:
    __version__ = _dist_version("scaleseal-pipeline")
except PackageNotFoundError:  # pragma: no cover - running from a source checkout
    __version__ = "0.0.0+source"

__all__ = ["__version__"]
