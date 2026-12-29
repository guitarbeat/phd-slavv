"""Helpers for processing-page state and result bookkeeping."""

from __future__ import annotations

import hashlib
import os
import tempfile
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import numpy as np

from slavv_python.engine.state.io import fingerprint_jsonable
from slavv_python.schema.app_run import AppRunState
from slavv_python.schema.results import PipelineResult, normalize_pipeline_result
from slavv_python.workflows.profiles import get_pipeline_profile_defaults

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, MutableMapping, Sequence

    from slavv_python.engine.state import RunSnapshot


PIPELINE_PROFILE_LABELS: dict[str, str] = {
    "paper": "Paper Path — tracing discovery (recommended)",
    "matlab_compat": "MATLAB-compat defaults — watershed in Advanced",
}

EDGE_METHOD_LABELS: dict[str, str] = {
    "tracing": "Tracing Discovery (Paper Path)",
    "watershed": "Watershed Discovery (Exact Route)",
}

ENERGY_PROJECTION_MODES: tuple[str, ...] = ("matlab", "paper")

STOP_AFTER_OPTIONS: dict[str, str] = {
    "Energy only": "energy",
    "Energy + Vertices": "vertices",
    "Energy + Vertices + Edges": "edges",
    "Full pipeline (Network)": "network",
}

FORCE_RERUN_OPTIONS: dict[str, str | None] = {
    "Use available stage results": None,
    "Energy": "energy",
    "Vertices": "vertices",
    "Edges": "edges",
    "Network": "network",
}

SAMPLE_VESSEL_DEFAULTS: dict[str, float] = {
    "processing_radius_smallest": 1.0,
    "processing_radius_largest": 5.0,
    "processing_scales_per_octave": 1.0,
}

PROFILE_WIDGET_DEFAULTS: dict[str, Callable[[Mapping[str, Any]], Any]] = {
    "processing_microns_per_voxel_y": lambda defaults: float(defaults["microns_per_voxel"][0]),
    "processing_microns_per_voxel_x": lambda defaults: float(defaults["microns_per_voxel"][1]),
    "processing_microns_per_voxel_z": lambda defaults: float(defaults["microns_per_voxel"][2]),
    "processing_approximating_psf": lambda defaults: bool(defaults["approximating_PSF"]),
    "processing_numerical_aperture": lambda defaults: float(defaults["numerical_aperture"]),
    "processing_excitation_wavelength": lambda defaults: float(
        defaults["excitation_wavelength_in_microns"]
    ),
    "processing_sample_index_of_refraction": lambda defaults: float(
        defaults["sample_index_of_refraction"]
    ),
    "processing_radius_smallest": lambda defaults: float(
        defaults["radius_of_smallest_vessel_in_microns"]
    ),
    "processing_radius_largest": lambda defaults: float(
        defaults["radius_of_largest_vessel_in_microns"]
    ),
    "processing_scales_per_octave": lambda defaults: float(defaults["scales_per_octave"]),
    "processing_energy_upper_bound": lambda defaults: float(defaults["energy_upper_bound"]),
    "processing_space_strel_apothem": lambda defaults: int(defaults["space_strel_apothem"]),
    "processing_space_strel_apothem_edges": lambda defaults: int(
        defaults["space_strel_apothem_edges"]
    ),
    "processing_length_dilation_ratio": lambda defaults: float(defaults["length_dilation_ratio"]),
    "processing_number_of_edges_per_vertex": lambda defaults: int(
        defaults["number_of_edges_per_vertex"]
    ),
    "processing_max_voxels_per_node": lambda defaults: int(defaults["max_voxels_per_node_energy"]),
    "processing_gaussian_to_ideal_ratio": lambda defaults: float(
        defaults["gaussian_to_ideal_ratio"]
    ),
    "processing_spherical_to_annular_ratio": lambda defaults: float(
        defaults["spherical_to_annular_ratio"]
    ),
    "processing_energy_projection_mode": lambda defaults: str(defaults["energy_projection_mode"]),
    "processing_energy_method": lambda defaults: str(defaults["energy_method"]),
    "processing_edge_method": lambda defaults: str(defaults["edge_method"]),
    "processing_step_size_per_origin_radius": lambda defaults: float(
        defaults["step_size_per_origin_radius"]
    ),
    "processing_max_edge_length_per_origin_radius": lambda defaults: float(
        defaults["max_edge_length_per_origin_radius"]
    ),
    "processing_max_edge_energy": lambda defaults: float(defaults["max_edge_energy"]),
    "processing_min_hair_length": lambda defaults: float(defaults["min_hair_length_in_microns"]),
}


@dataclass(frozen=True)
class ProcessingDraft:
    """Typed parameter draft collected from the processing page widgets."""

    pipeline_profile: str
    microns_per_voxel_y: float
    microns_per_voxel_x: float
    microns_per_voxel_z: float
    approximating_psf: bool
    radius_smallest: float
    radius_largest: float
    scales_per_octave: float
    energy_upper_bound: float
    space_strel_apothem: int
    space_strel_apothem_edges: int
    length_dilation_ratio: float
    number_of_edges_per_vertex: int
    max_voxels_per_node: int
    gaussian_to_ideal_ratio: float
    spherical_to_annular_ratio: float
    energy_method: str
    energy_projection_mode: str
    edge_method: str
    step_size_per_origin_radius: float
    max_edge_length_per_origin_radius: float
    max_edge_energy: float
    min_hair_length_in_microns: float
    numerical_aperture: float | None = None
    excitation_wavelength: float | None = None
    sample_index_of_refraction: float | None = None

    @classmethod
    def from_session_state(
        cls,
        session_state: Mapping[str, Any],
        *,
        pipeline_profile: str | None = None,
    ) -> ProcessingDraft:
        """Build a typed draft from processing widget keys in session state."""
        profile = (
            str(pipeline_profile)
            if pipeline_profile is not None
            else str(session_state.get("processing_pipeline_profile", "paper"))
        )
        approximating_psf = bool(session_state["processing_approximating_psf"])
        return cls(
            pipeline_profile=profile,
            microns_per_voxel_y=float(session_state["processing_microns_per_voxel_y"]),
            microns_per_voxel_x=float(session_state["processing_microns_per_voxel_x"]),
            microns_per_voxel_z=float(session_state["processing_microns_per_voxel_z"]),
            approximating_psf=approximating_psf,
            radius_smallest=float(session_state["processing_radius_smallest"]),
            radius_largest=float(session_state["processing_radius_largest"]),
            scales_per_octave=float(session_state["processing_scales_per_octave"]),
            energy_upper_bound=float(session_state["processing_energy_upper_bound"]),
            space_strel_apothem=int(session_state["processing_space_strel_apothem"]),
            space_strel_apothem_edges=int(session_state["processing_space_strel_apothem_edges"]),
            length_dilation_ratio=float(session_state["processing_length_dilation_ratio"]),
            number_of_edges_per_vertex=int(session_state["processing_number_of_edges_per_vertex"]),
            max_voxels_per_node=int(session_state["processing_max_voxels_per_node"]),
            gaussian_to_ideal_ratio=float(session_state["processing_gaussian_to_ideal_ratio"]),
            spherical_to_annular_ratio=float(
                session_state["processing_spherical_to_annular_ratio"]
            ),
            energy_method=str(session_state["processing_energy_method"]),
            energy_projection_mode=str(session_state["processing_energy_projection_mode"]),
            edge_method=str(session_state["processing_edge_method"]),
            step_size_per_origin_radius=float(
                session_state["processing_step_size_per_origin_radius"]
            ),
            max_edge_length_per_origin_radius=float(
                session_state["processing_max_edge_length_per_origin_radius"]
            ),
            max_edge_energy=float(session_state["processing_max_edge_energy"]),
            min_hair_length_in_microns=float(session_state["processing_min_hair_length"]),
            numerical_aperture=(
                float(session_state["processing_numerical_aperture"]) if approximating_psf else None
            ),
            excitation_wavelength=(
                float(session_state["processing_excitation_wavelength"])
                if approximating_psf
                else None
            ),
            sample_index_of_refraction=(
                float(session_state["processing_sample_index_of_refraction"])
                if approximating_psf
                else None
            ),
        )

    def radius_error(self) -> str | None:
        """Return an inline error message when vessel radius bounds are inverted."""
        if self.radius_largest <= self.radius_smallest:
            return "Largest radius must be greater than smallest radius"
        return None

    def wavelength_warning(self) -> str | None:
        """Return a warning when PSF excitation wavelength is outside the typical range."""
        if (
            self.approximating_psf
            and self.excitation_wavelength is not None
            and not is_excitation_wavelength_typical(self.excitation_wavelength)
        ):
            return (
                "Excitation wavelength is outside the typical two-photon range "
                "(0.7-3.0 µm). Please verify this value."
            )
        return None

    def estimated_scale_count(self) -> int | None:
        """Return the approximate number of scales for the current radius range."""
        return estimate_scale_count(
            self.radius_smallest,
            self.radius_largest,
            self.scales_per_octave,
        )

    def to_parameters(self) -> dict[str, Any]:
        """Serialize the draft into the dict accepted by ``validate_parameters``."""
        parameters: dict[str, Any] = {
            "pipeline_profile": self.pipeline_profile,
            "microns_per_voxel": [
                self.microns_per_voxel_y,
                self.microns_per_voxel_x,
                self.microns_per_voxel_z,
            ],
            "radius_of_smallest_vessel_in_microns": self.radius_smallest,
            "radius_of_largest_vessel_in_microns": self.radius_largest,
            "approximating_PSF": self.approximating_psf,
            "scales_per_octave": self.scales_per_octave,
            "energy_upper_bound": self.energy_upper_bound,
            "space_strel_apothem": self.space_strel_apothem,
            "space_strel_apothem_edges": self.space_strel_apothem_edges,
            "length_dilation_ratio": self.length_dilation_ratio,
            "number_of_edges_per_vertex": self.number_of_edges_per_vertex,
            "max_voxels_per_node_energy": self.max_voxels_per_node,
            "gaussian_to_ideal_ratio": self.gaussian_to_ideal_ratio,
            "spherical_to_annular_ratio": self.spherical_to_annular_ratio,
            "energy_method": self.energy_method,
            "energy_projection_mode": self.energy_projection_mode,
            "edge_method": self.edge_method,
            "step_size_per_origin_radius": self.step_size_per_origin_radius,
            "max_edge_length_per_origin_radius": self.max_edge_length_per_origin_radius,
            "max_edge_energy": self.max_edge_energy,
            "min_hair_length_in_microns": self.min_hair_length_in_microns,
        }
        if self.approximating_psf:
            if (
                self.numerical_aperture is None
                or self.excitation_wavelength is None
                or self.sample_index_of_refraction is None
            ):
                raise ValueError("PSF parameters are required when approximating_PSF is enabled.")
            parameters.update(
                {
                    "numerical_aperture": self.numerical_aperture,
                    "excitation_wavelength_in_microns": self.excitation_wavelength,
                    "sample_index_of_refraction": self.sample_index_of_refraction,
                }
            )
        return parameters


def sync_processing_profile_defaults(
    session_state: MutableMapping[str, Any],
    profile: str,
) -> dict[str, Any]:
    """Reset profile-backed widget defaults when the selected profile changes."""
    defaults = get_pipeline_profile_defaults(profile)
    previous_profile = session_state.get("processing_profile_applied")
    if previous_profile != profile:
        for state_key, builder in PROFILE_WIDGET_DEFAULTS.items():
            session_state[state_key] = builder(defaults)
        session_state["processing_profile_applied"] = profile
    else:
        for state_key, builder in PROFILE_WIDGET_DEFAULTS.items():
            session_state.setdefault(state_key, builder(defaults))
    return dict(defaults)


def apply_sample_vessel_defaults(
    session_state: MutableMapping[str, Any],
    *,
    pipeline_profile: str,
    sample_id: str,
) -> bool:
    """Apply compact built-in sample vessel defaults once per profile/sample pair."""
    sample_defaults_key = f"{pipeline_profile}:{sample_id}"
    if session_state.get("processing_sample_defaults_applied") != sample_defaults_key:
        for state_key, value in SAMPLE_VESSEL_DEFAULTS.items():
            session_state[state_key] = value
        session_state["processing_sample_defaults_applied"] = sample_defaults_key
        return True
    return False


def normalize_select_option(
    session_state: MutableMapping[str, Any],
    key: str,
    options: Sequence[str],
    *,
    fallback: str,
) -> str:
    """Ensure a selectbox session-state key holds one of the allowed options."""
    current = str(session_state.get(key, fallback))
    if current not in options:
        session_state[key] = fallback
        return fallback
    return current


def is_excitation_wavelength_typical(wavelength: float) -> bool:
    """Return whether excitation wavelength falls in the typical two-photon range."""
    return 0.7 <= wavelength <= 3.0


def estimate_scale_count(
    radius_smallest: float,
    radius_largest: float,
    scales_per_octave: float,
) -> int | None:
    """Return approximate Hessian scale count, or None when bounds are invalid."""
    if radius_largest <= radius_smallest:
        return None
    volume_ratio = (radius_largest / radius_smallest) ** 3
    return int(np.log(volume_ratio) / np.log(2) * scales_per_octave) + 3


def build_processing_metric_cards(
    results: Mapping[str, Any] | PipelineResult,
    processing_metrics: Mapping[str, int],
) -> list[dict[str, Any]]:
    """Return metric card descriptors matching post-run stage availability."""
    return [
        {
            "label": "Vertices",
            "value": processing_metrics["vertices"] if "vertices" in results else "N/A",
            "help": "Total vertices detected in the volume",
        },
        {
            "label": "Edges",
            "value": processing_metrics["edges"] if "edges" in results else "N/A",
            "help": "Number of vessel segments traced",
        },
        {
            "label": "Strands",
            "value": processing_metrics["strands"] if "network" in results else "N/A",
            "help": "Connected components in the network",
        },
        {
            "label": "Bifurcations",
            "value": processing_metrics["bifurcations"] if "network" in results else "N/A",
            "help": "Detected branching points",
        },
    ]


def build_processing_run_dir(upload_bytes: bytes, validated_params: dict[str, object]) -> str:
    """Return a stable run directory per input file and validated parameter set."""
    file_hash = hashlib.md5(upload_bytes).hexdigest()[:12]
    params_hash = fingerprint_jsonable(validated_params)[:12]
    return os.path.join(tempfile.gettempdir(), "slavv_runs", f"{file_hash}_{params_hash}")


def load_processing_snapshot(
    session_state: Mapping[str, Any],
    *,
    snapshot_loader,
) -> RunSnapshot | None:
    """Load the current run snapshot from session state when a run dir exists."""
    run_dir = session_state.get("current_run_dir")
    if not run_dir:
        return None
    return snapshot_loader(run_dir)


def summarize_processing_metrics(
    processing_results: AppRunState | PipelineResult | Mapping[str, Any],
) -> dict[str, int]:
    """Return lightweight post-run counts for processing-page metrics."""
    pipeline = AppRunState.from_value(processing_results).pipeline
    return {
        "vertices": len(pipeline.vertices.positions) if pipeline.vertices is not None else 0,
        "edges": len(pipeline.edges.traces) if pipeline.edges is not None else 0,
        "strands": len(pipeline.network.strands) if pipeline.network is not None else 0,
        "bifurcations": len(pipeline.network.bifurcations) if pipeline.network is not None else 0,
    }


def store_processing_session_state(
    session_state: MutableMapping[str, Any],
    *,
    results: PipelineResult | Mapping[str, Any],
    validated_params: dict[str, Any],
    image_shape: tuple[int, ...],
    dataset_name: str,
    run_dir: str | None,
    final_snapshot: RunSnapshot | None,
    original_volume: np.ndarray | None = None,
) -> None:
    """Persist completed processing state and clear derived stale session keys."""
    pipeline = (
        results if isinstance(results, PipelineResult) else normalize_pipeline_result(dict(results))
    )
    session_state["processing_results"] = AppRunState(
        pipeline=pipeline,
        image_shape=image_shape,
        dataset_name=dataset_name,
        run_dir=run_dir,
    )
    session_state["parameters"] = validated_params
    session_state["image_shape"] = image_shape
    session_state["dataset_name"] = dataset_name
    session_state["current_run_dir"] = run_dir
    session_state["run_read_only"] = False
    session_state["run_snapshot"] = final_snapshot.to_dict() if final_snapshot is not None else None
    if original_volume is not None:
        session_state["curation_source_volume"] = np.asarray(original_volume)
    else:
        session_state.pop("curation_source_volume", None)
    session_state.pop("curation_baseline_counts", None)
    session_state.pop("last_curation_mode", None)
    session_state.pop("share_report_prepared_signature", None)
    session_state.pop("analysis_stats", None)
    session_state.pop("matlab_curator_session", None)
    session_state.pop("matlab_curator_payload_cache", None)
    session_state["matlab_curator_generation"] = (
        int(session_state.get("matlab_curator_generation", 0)) + 1
    )


__all__ = [
    "EDGE_METHOD_LABELS",
    "ENERGY_PROJECTION_MODES",
    "FORCE_RERUN_OPTIONS",
    "PIPELINE_PROFILE_LABELS",
    "PROFILE_WIDGET_DEFAULTS",
    "SAMPLE_VESSEL_DEFAULTS",
    "STOP_AFTER_OPTIONS",
    "ProcessingDraft",
    "apply_sample_vessel_defaults",
    "build_processing_metric_cards",
    "build_processing_run_dir",
    "estimate_scale_count",
    "is_excitation_wavelength_typical",
    "load_processing_snapshot",
    "normalize_select_option",
    "store_processing_session_state",
    "summarize_processing_metrics",
    "sync_processing_profile_defaults",
]
