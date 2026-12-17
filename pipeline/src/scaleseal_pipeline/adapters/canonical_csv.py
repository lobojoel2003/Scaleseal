"""Records already in the Scaleseal canonical CSV format.

This is how records-request data is loaded: convert the agency's file with
``scaleseal convert`` (or by hand, using the template), then load it with
``scaleseal import``.
"""

from __future__ import annotations

import io

from ..canonical import read_csv
from .base import Adapter, ParseReport, SourceDocument, register


@register
class CanonicalCsvAdapter(Adapter):
    key = "canonical-csv"
    title = "Scaleseal canonical CSV (records requests, volunteer data)"
    jurisdiction = "*"
    kind = "records_request"

    def parse(self, document: SourceDocument) -> ParseReport:
        result = read_csv(io.StringIO(document.text()))
        return ParseReport(records=result.records, warnings=[str(e) for e in result.errors])
