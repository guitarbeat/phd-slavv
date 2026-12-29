"""Helpers for keeping curated app results internally consistent."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from slavv_python.schema.app_run import (
    AppRunState,
    counts_from_app_run,
    get_app_run,
    rebuild_network_for_curation,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, MutableMapping


CURATION_MODE_AUTOMATIC = "Automatic filtering"
CURATION_MODE_ML = "Model-assisted filtering"
CURATION_MODE_DESKTOP = "Desktop curator (Qt / napari)"

DESKTOP_BACKEND_LABELS: tuple[str, ...] = (
    "Qt/PyVista (default)",
    "napari (experimental)",
)


def resolve_desktop_backend(label: str) -> str:
    """Map desktop curator backend label to internal backend identifier."""
    return "napari" if label.startswith("napari") else "qt"


@dataclass(frozen=True)
class CurationDraft:
    """Typed parameter draft collected from the curation page widgets."""

    vertex_energy_threshold: float = -0.1
    min_vertex_radius: float = 0.5
    boundary_margin: int = 5
    contrast_threshold: float = 0.1
    min_edge_length: float = 2.0
    max_edge_tortuosity: float = 3.0
    max_connection_distance: float = 5.0
    vertex_confidence_threshold: float = 0.5
    edge_confidence_threshold: float = 0.5
    desktop_backend_label: str = DESKTOP_BACKEND_LABELS[0]

    @property
    def desktop_backend(self) -> str:
        """Return the internal backend key for the selected desktop curator label."""
        return resolve_desktop_backend(self.desktop_backend_label)

    def to_auto_params(self, *, image_shape: Any) -> dict[str, Any]:
        """Serialize automatic-filtering rules for ``AutomaticCurator``."""
        return {
            "vertex_energy_threshold": self.vertex_energy_threshold,
            "min_vertex_radius": self.min_vertex_radius,
            "boundary_margin": self.boundary_margin,
            "contrast_threshold": self.contrast_threshold,
            "min_edge_length": self.min_edge_length,
            "max_edge_tortuosity": self.max_edge_tortuosity,
            "max_connection_distance": self.max_connection_distance,
            "image_shape": image_shape,
        }


def is_ml_curator_ready(ml_curator: Any) -> bool:
    """Return whether an ML curator holds at least one loaded or trained classifier."""
    return ml_curator is not None and (
        ml_curator.vertex_classifier is not None or ml_curator.edge_classifier is not None
    )


def build_curation_metric_deltas(
    baseline_counts: Mapping[str, int],
    current_counts: Mapping[str, int],
    *,
    include_help: bool = True,
) -> list[dict[str, Any]]:
    """Return Vertex and Edge metric card descriptors with deltas from baseline."""
    help_text = "Change relative to the pre-curation baseline" if include_help else None
    return [
        {
            "label": label,
            "value": current_counts[label],
            "delta": current_counts[label] - baseline_counts[label],
            "help": help_text,
        }
        for label in ("Vertices", "Edges")
    ]


def summarize_processing_counts(
    processing_results: AppRunState | Mapping[str, Any],
) -> dict[str, int]:
    """Return the key count metrics used for curation comparisons."""
    return counts_from_app_run(AppRunState.from_value(processing_results))


def sync_curated_processing_results(
    processing_results: AppRunState | Mapping[str, Any],
    curated_vertices: dict[str, Any],
    curated_edges: dict[str, Any],
    *,
    baseline_counts: dict[str, int] | None = None,
) -> tuple[AppRunState, dict[str, int], dict[str, int]]:
    """Return updated processing results with a rebuilt network and stable baseline counts."""
    app_run = AppRunState.from_value(processing_results)
    preserved_baseline = (
        dict(baseline_counts)
        if baseline_counts is not None
        else summarize_processing_counts(app_run)
    )
    updated_run = rebuild_network_for_curation(app_run, curated_vertices, curated_edges)
    current_counts = summarize_processing_counts(updated_run)
    return updated_run, preserved_baseline, current_counts


def apply_curated_session_results(
    session_state: MutableMapping[str, Any],
    curated_vertices: dict[str, Any],
    curated_edges: dict[str, Any],
    *,
    curation_mode: str,
) -> tuple[dict[str, int], dict[str, int]]:
    """Apply curated vertices and edges to session state and clear stale derived data."""
    updated_run, baseline_counts, current_counts = sync_curated_processing_results(
        get_app_run(session_state),
        curated_vertices,
        curated_edges,
        baseline_counts=session_state.get("curation_baseline_counts"),
    )
    session_state["processing_results"] = updated_run
    session_state["curation_baseline_counts"] = baseline_counts
    session_state["last_curation_mode"] = curation_mode
    session_state.pop("share_report_prepared_signature", None)
    session_state.pop("analysis_stats", None)
    return baseline_counts, current_counts


def build_curation_stats_rows(
    baseline_counts: dict[str, int],
    current_counts: dict[str, int],
) -> list[dict[str, str | int]]:
    """Build curation comparison rows with signed deltas."""
    rows: list[dict[str, str | int]] = []
    for component in ("Vertices", "Edges", "Strands", "Bifurcations"):
        original = int(baseline_counts.get(component, 0))
        current = int(current_counts.get(component, 0))
        delta = current - original
        change_pct = (
            "n/a" if original == 0 and current != 0 else f"{((delta / original) * 100.0):+.2f}"
        )
        if original == 0 and current == 0:
            change_pct = "+0.00"
        rows.append(
            {
                "Component": component,
                "Original": original,
                "Current": current,
                "Delta": delta,
                "Change (%)": change_pct,
            }
        )
    return rows


__all__ = [
    "CURATION_MODE_AUTOMATIC",
    "CURATION_MODE_DESKTOP",
    "CURATION_MODE_ML",
    "DESKTOP_BACKEND_LABELS",
    "CurationDraft",
    "apply_curated_session_results",
    "build_curation_metric_deltas",
    "build_curation_stats_rows",
    "is_ml_curator_ready",
    "resolve_desktop_backend",
    "summarize_processing_counts",
    "sync_curated_processing_results",
]
