"""Validate a dated, attributed evidence snapshot without fetching sources."""

import calendar
import math
import re
from datetime import date
from urllib.parse import urlsplit

from ai_econ.io import read_json

FIELDS = {
    "id",
    "measure",
    "geography",
    "population",
    "period",
    "released_on",
    "unit",
    "value",
    "status",
    "source",
    "interpretation",
}
TEXT_FIELDS = FIELDS - {"released_on", "value", "source"}
STATUSES = {"observed", "research_estimate", "benchmark", "gap"}


def _latest_possible_release(value):
    if not isinstance(value, str):
        raise TypeError("release date must be YYYY-MM-DD or YYYY-MM")
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}", value):
        first = date.fromisoformat(value + "-01")
        return first.replace(day=calendar.monthrange(first.year, first.month)[1])
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise TypeError("release date must be YYYY-MM-DD or YYYY-MM")
    return date.fromisoformat(value)


def _valid_source(value):
    if not isinstance(value, str) or not value.startswith("https://"):
        return False
    if any(character.isspace() or ord(character) < 32 for character in value):
        return False
    url = urlsplit(value)
    return bool(url.hostname) and url.username is None and url.password is None


def load_evidence(path):
    snapshot = read_json(path)
    if set(snapshot) != {"as_of", "observations"}:
        raise ValueError("evidence needs as_of and observations")
    as_of = snapshot["as_of"]
    if not isinstance(as_of, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", as_of):
        raise ValueError("evidence as_of must be YYYY-MM-DD")
    cutoff = date.fromisoformat(as_of)
    observations = snapshot["observations"]
    if not isinstance(observations, list) or not observations:
        raise ValueError("evidence observations must be a nonempty list")
    identifiers = set()
    for index, row in enumerate(observations, 1):
        if not isinstance(row, dict) or set(row) != FIELDS:
            raise ValueError(f"evidence row {index} has the wrong fields")
        if any(not isinstance(row[field], str) or not row[field].strip() for field in TEXT_FIELDS):
            raise ValueError(f"evidence row {index} has a missing text field")
        identifier = row["id"]
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", identifier) or identifier in identifiers:
            raise ValueError(f"invalid or duplicate evidence id: {identifier}")
        identifiers.add(identifier)
        status, value, source, published = (
            row[key] for key in ("status", "value", "source", "released_on")
        )
        if status not in STATUSES:
            raise ValueError(f"{identifier}: invalid evidence status")
        if status == "gap":
            if value is not None:
                raise ValueError(f"{identifier}: a gap must have a null value")
        elif type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"{identifier}: require a finite numeric observation")
        if (source is not None or status != "gap") and not _valid_source(source):
            raise ValueError(f"{identifier}: require a public HTTPS source")
        if (published is not None or status != "gap") and _latest_possible_release(
            published
        ) > cutoff:
            raise ValueError(f"{identifier}: release date falls after the evidence cutoff")
    return snapshot
