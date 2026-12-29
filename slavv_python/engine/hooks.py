"""Optional dependency-inversion hooks for pipeline execution telemetry and persistence.

Lower-level pipeline modules import only these Protocols and standalone defaults,
keeping ``pipeline/`` free of upward imports into ``analytics/``.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from slavv_python.engine.constants import WRITER_LEASE_PATH
from slavv_python.engine.state.io import (
    atomic_write_json,
    atomic_write_text,
    fingerprint_file,
    load_json_dict,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

EDGE_TIMING_SCHEMA_VERSION = 1


def utc_now_iso() -> str:
    """Return the current UTC time in ISO 8601 format."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def default_load_writer_lease(run_root: Path) -> dict[str, Any] | None:
    """Load the run-local writer lease JSON object if present."""
    payload = load_json_dict(run_root.expanduser().resolve() / WRITER_LEASE_PATH)
    return payload if isinstance(payload, dict) else None


def default_write_timing(path: Path, payload: dict[str, Any]) -> Path:
    """Persist timing JSON and its physical-file SHA-256 sidecar."""
    atomic_write_json(path, payload)
    hash_path = path.with_name(f"{path.name}.sha256")
    atomic_write_text(hash_path, fingerprint_file(path))
    return path


def build_edge_timing_payload(
    *,
    initialization_seconds: float,
    discovery_seconds: float,
    selection_seconds: float | None,
    candidate_count: int,
    edge_count: int | None,
    exact_route: bool,
    writer_authorized: bool,
    started_at: str | None = None,
    completed_at: str | None = None,
    discovery_completed_at: str | None = None,
) -> dict[str, Any]:
    """Build the stable, JSON-safe timing contract for an Edges execution."""
    initialization = max(0.0, float(initialization_seconds))
    discovery = max(0.0, float(discovery_seconds))
    selection = None if selection_seconds is None else max(0.0, float(selection_seconds))
    status = "completed" if selection is not None else "discovery_complete"
    discovery_span_key = (
        "watershed_discovery_seconds" if exact_route else "tracing_discovery_seconds"
    )
    return {
        "schema_version": EDGE_TIMING_SCHEMA_VERSION,
        "stage": "edges",
        "profile": "exact-route" if exact_route else "paper",
        "exact_route": bool(exact_route),
        "writer_authorized": bool(writer_authorized),
        "discovery_strategy": "watershed" if exact_route else "tracing",
        "precision": "float64" if exact_route else "float32",
        "status": status,
        "started_at": started_at or utc_now_iso(),
        "discovery_completed_at": discovery_completed_at,
        "completed_at": (completed_at or utc_now_iso()) if status == "completed" else None,
        "candidate_count": int(candidate_count),
        "edge_count": None if edge_count is None else int(edge_count),
        "initialization_seconds": initialization,
        "discovery_seconds": discovery,
        "selection_seconds": selection,
        "total_seconds": initialization + discovery + (selection or 0.0),
        "spans": {
            "initialization_seconds": initialization,
            discovery_span_key: discovery,
            "edge_selection_seconds": selection,
        },
    }


@dataclass(frozen=True)
class EdgeTimingRecord:
    """Durable observational record for one Edges execution.

    Models discovery and selection as separate spans so callers can persist it
    without exposing algorithm internals or changing checkpoint formats.
    """

    initialization_seconds: float
    discovery_seconds: float
    selection_seconds: float | None
    candidate_count: int
    edge_count: int | None
    exact_route: bool
    writer_authorized: bool
    started_at: str
    completed_at: str | None
    discovery_completed_at: str | None = None

    def to_payload(self) -> dict[str, Any]:
        return build_edge_timing_payload(
            initialization_seconds=self.initialization_seconds,
            discovery_seconds=self.discovery_seconds,
            selection_seconds=self.selection_seconds,
            candidate_count=self.candidate_count,
            edge_count=self.edge_count,
            exact_route=self.exact_route,
            writer_authorized=self.writer_authorized,
            started_at=self.started_at,
            completed_at=self.completed_at,
            discovery_completed_at=self.discovery_completed_at,
        )


@runtime_checkable
class WriterLeaseLoader(Protocol):
    """Loads a run-local writer lease record for authorization checks."""

    def __call__(self, run_root: Path) -> dict[str, Any] | None: ...


@runtime_checkable
class TimingWriter(Protocol):
    """Persists a JSON-safe timing payload for a stage artifact path."""

    def __call__(self, path: Path, payload: dict[str, Any]) -> Path: ...


@runtime_checkable
class EdgeTimingBuilder(Protocol):
    """Builds the durable timing payload for an Edges execution."""

    def __call__(
        self,
        *,
        initialization_seconds: float,
        discovery_seconds: float,
        selection_seconds: float | None,
        candidate_count: int,
        edge_count: int | None,
        exact_route: bool,
        writer_authorized: bool,
        started_at: str | None = None,
        completed_at: str | None = None,
        discovery_completed_at: str | None = None,
    ) -> dict[str, Any]: ...


@dataclass(frozen=True)
class EdgeTelemetryHooks:
    """Injectable hooks for edge-stage lease authorization and split timing."""

    load_writer_lease: WriterLeaseLoader = default_load_writer_lease
    write_timing: TimingWriter = default_write_timing
    build_timing_payload: EdgeTimingBuilder = build_edge_timing_payload
    now_iso: Callable[[], str] = utc_now_iso


DEFAULT_EDGE_TELEMETRY_HOOKS = EdgeTelemetryHooks()

_registered_edge_telemetry_hooks: EdgeTelemetryHooks | None = None
_registered_candidate_persistence_factory: Callable[[], Any] | None = None


def get_edge_telemetry_hooks() -> EdgeTelemetryHooks:
    """Return registered edge telemetry hooks or the standalone defaults."""
    return (
        _registered_edge_telemetry_hooks
        if _registered_edge_telemetry_hooks is not None
        else DEFAULT_EDGE_TELEMETRY_HOOKS
    )


def register_edge_telemetry_hooks(hooks: EdgeTelemetryHooks | None) -> None:
    """Install or clear (when ``None``) process-level edge telemetry hooks."""
    global _registered_edge_telemetry_hooks
    _registered_edge_telemetry_hooks = hooks


def get_edge_candidate_persistence_factory() -> Callable[[], Any] | None:
    """Return the registered parity candidate-persistence factory, if any."""
    return _registered_candidate_persistence_factory


def register_edge_candidate_persistence_factory(
    factory: Callable[[], Any] | None,
) -> None:
    """Install or clear (when ``None``) the parity candidate-persistence factory."""
    global _registered_candidate_persistence_factory
    _registered_candidate_persistence_factory = factory


__all__ = [
    "DEFAULT_EDGE_TELEMETRY_HOOKS",
    "EDGE_TIMING_SCHEMA_VERSION",
    "EdgeTelemetryHooks",
    "EdgeTimingBuilder",
    "EdgeTimingRecord",
    "TimingWriter",
    "WriterLeaseLoader",
    "build_edge_timing_payload",
    "default_load_writer_lease",
    "default_write_timing",
    "get_edge_candidate_persistence_factory",
    "get_edge_telemetry_hooks",
    "register_edge_candidate_persistence_factory",
    "register_edge_telemetry_hooks",
    "utc_now_iso",
]
