"""Registry of extractable area boundary sources."""

from __future__ import annotations

from collections.abc import Callable

from areas.common import AreaExport
from areas.dwr_gsa import extract_dwr_gsa_pajaro
from areas.pvhm import extract_pvhm

Extractor = Callable[[], AreaExport]

EXTRACTORS: dict[str, Extractor] = {
    "pvhm": extract_pvhm,
    "dwr_gsa_pajaro": extract_dwr_gsa_pajaro,
}


def list_layers() -> list[str]:
    return sorted(EXTRACTORS)


def extract(layer_id: str) -> AreaExport:
    if layer_id not in EXTRACTORS:
        known = ", ".join(list_layers())
        raise KeyError(f"Unknown layer {layer_id!r}. Available: {known}")
    return EXTRACTORS[layer_id]()
