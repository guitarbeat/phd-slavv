"""Durable timing payloads for the Phase 2 Edges profile.

Observational only: this records existing discovery and selection spans without
changing either algorithm or array layout.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from slavv_python.analytics.parity.utils import write_json_with_hash
from slavv_python.engine.hooks import (
    EDGE_TIMING_SCHEMA_VERSION as SCHEMA_VERSION,
)
from slavv_python.engine.hooks import (
    EdgeTimingRecord as EdgeTimingRecord,
)
from slavv_python.engine.hooks import (
    build_edge_timing_payload as build_edge_timing_payload,
)

if TYPE_CHECKING:
    from pathlib import Path


def write_edge_timing(path: Path, payload: dict[str, Any]) -> Path:
    """Persist timing JSON and a physical-file SHA-256 sidecar."""
    return write_json_with_hash(path, payload)


__all__ = [
    "SCHEMA_VERSION",
    "EdgeTimingRecord",
    "build_edge_timing_payload",
    "write_edge_timing",
]
