"""Source adapters. Importing this package registers every built-in adapter."""

from . import canonical_csv, nc_ncda, tabular
from .base import Adapter, ParseReport, SourceDocument, get_adapter, register, registry

__all__ = [
    "Adapter",
    "ParseReport",
    "SourceDocument",
    "canonical_csv",
    "get_adapter",
    "nc_ncda",
    "register",
    "registry",
    "tabular",
]
