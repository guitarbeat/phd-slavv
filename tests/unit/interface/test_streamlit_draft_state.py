"""Headless unit tests for extracted Streamlit processing and curation draft state."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from slavv_python.interface.streamlit.state.curation import (
    DESKTOP_BACKEND_LABELS,
    CurationDraft,
    build_curation_metric_deltas,
    is_ml_curator_ready,
    resolve_desktop_backend,
)
from slavv_python.interface.streamlit.state.processing import (
    PROFILE_WIDGET_DEFAULTS,
    ProcessingDraft,
    apply_sample_vessel_defaults,
    build_processing_metric_cards,
    estimate_scale_count,
    is_excitation_wavelength_typical,
    normalize_select_option,
    sync_processing_profile_defaults,
)
from slavv_python.utils import validate_parameters


@pytest.mark.unit
def test_sync_processing_profile_defaults_resets_on_profile_change() -> None:
    session_state: dict[str, object] = {}
    paper_defaults = sync_processing_profile_defaults(session_state, "paper")
    assert session_state["processing_profile_applied"] == "paper"
    assert (
        session_state["processing_energy_projection_mode"]
        == paper_defaults["energy_projection_mode"]
    )
    assert set(PROFILE_WIDGET_DEFAULTS).issubset(session_state)

    session_state["processing_radius_smallest"] = 7.5
    sync_processing_profile_defaults(session_state, "paper")
    assert session_state["processing_radius_smallest"] == 7.5

    matlab_defaults = sync_processing_profile_defaults(session_state, "matlab_compat")
    assert session_state["processing_profile_applied"] == "matlab_compat"
    assert (
        session_state["processing_energy_projection_mode"]
        == matlab_defaults["energy_projection_mode"]
    )
    assert session_state["processing_radius_smallest"] == float(
        matlab_defaults["radius_of_smallest_vessel_in_microns"]
    )


@pytest.mark.unit
def test_apply_sample_vessel_defaults_applies_once_per_profile_and_sample() -> None:
    session_state: dict[str, object] = {}
    assert (
        apply_sample_vessel_defaults(
            session_state,
            pipeline_profile="paper",
            sample_id="branching",
        )
        is True
    )
    assert session_state["processing_radius_smallest"] == 1.0
    assert session_state["processing_radius_largest"] == 5.0
    assert session_state["processing_scales_per_octave"] == 1.0
    assert session_state["processing_sample_defaults_applied"] == "paper:branching"

    session_state["processing_radius_largest"] = 12.0
    assert (
        apply_sample_vessel_defaults(
            session_state,
            pipeline_profile="paper",
            sample_id="branching",
        )
        is False
    )
    assert session_state["processing_radius_largest"] == 12.0

    assert (
        apply_sample_vessel_defaults(
            session_state,
            pipeline_profile="matlab_compat",
            sample_id="branching",
        )
        is True
    )
    assert session_state["processing_radius_largest"] == 5.0


@pytest.mark.unit
def test_normalize_select_option_replaces_invalid_value_and_keeps_valid() -> None:
    session_state: dict[str, object] = {"processing_energy_method": "cupy_hessian"}
    assert (
        normalize_select_option(
            session_state,
            "processing_energy_method",
            ["hessian", "frangi"],
            fallback="hessian",
        )
        == "hessian"
    )
    assert session_state["processing_energy_method"] == "hessian"

    assert (
        normalize_select_option(
            session_state,
            "processing_energy_method",
            ["hessian", "frangi"],
            fallback="frangi",
        )
        == "hessian"
    )


@pytest.mark.unit
def test_processing_draft_round_trips_and_validates_with_psf_on_and_off() -> None:
    session_state: dict[str, object] = {}
    sync_processing_profile_defaults(session_state, "paper")
    draft = ProcessingDraft.from_session_state(session_state, pipeline_profile="paper")
    params = draft.to_parameters()
    assert params["numerical_aperture"] == draft.numerical_aperture
    assert params["excitation_wavelength_in_microns"] == draft.excitation_wavelength
    assert params["sample_index_of_refraction"] == draft.sample_index_of_refraction
    assert validate_parameters(params)["pipeline_profile"] == "paper"
    assert draft.radius_error() is None
    assert draft.wavelength_warning() is None
    assert draft.estimated_scale_count() == estimate_scale_count(
        draft.radius_smallest, draft.radius_largest, draft.scales_per_octave
    )

    session_state["processing_approximating_psf"] = False
    no_psf_draft = ProcessingDraft.from_session_state(session_state, pipeline_profile="paper")
    no_psf_params = no_psf_draft.to_parameters()
    assert "numerical_aperture" not in no_psf_params
    assert "excitation_wavelength_in_microns" not in no_psf_params
    assert "sample_index_of_refraction" not in no_psf_params
    assert validate_parameters(no_psf_params)["approximating_PSF"] is False


@pytest.mark.unit
def test_processing_draft_reports_radius_and_wavelength_guards_and_metric_cards() -> None:
    session_state: dict[str, object] = {}
    sync_processing_profile_defaults(session_state, "paper")
    session_state["processing_radius_smallest"] = 10.0
    session_state["processing_radius_largest"] = 5.0
    session_state["processing_excitation_wavelength"] = 0.5
    draft = ProcessingDraft.from_session_state(session_state, pipeline_profile="paper")
    assert draft.radius_error() == "Largest radius must be greater than smallest radius"
    assert draft.estimated_scale_count() is None
    assert draft.wavelength_warning() is not None
    assert is_excitation_wavelength_typical(0.5) is False
    assert is_excitation_wavelength_typical(1.3) is True

    cards = build_processing_metric_cards(
        {"vertices": {}, "edges": {}},
        {"vertices": 4, "edges": 3, "strands": 2, "bifurcations": 1},
    )
    assert [(card["label"], card["value"]) for card in cards] == [
        ("Vertices", 4),
        ("Edges", 3),
        ("Strands", "N/A"),
        ("Bifurcations", "N/A"),
    ]


@pytest.mark.unit
def test_processing_draft_requires_psf_fields_when_enabled() -> None:
    session_state: dict[str, object] = {}
    sync_processing_profile_defaults(session_state, "paper")
    session_state["processing_approximating_psf"] = False
    base = ProcessingDraft.from_session_state(session_state, pipeline_profile="paper")
    broken = ProcessingDraft(**{**base.__dict__, "approximating_psf": True})
    with pytest.raises(ValueError, match="PSF parameters are required"):
        broken.to_parameters()


@pytest.mark.unit
def test_curation_draft_and_helpers() -> None:
    draft = CurationDraft()
    assert draft.desktop_backend == "qt"
    assert resolve_desktop_backend(DESKTOP_BACKEND_LABELS[1]) == "napari"
    params = draft.to_auto_params(image_shape=(8, 16, 32))
    assert params == {
        "vertex_energy_threshold": -0.1,
        "min_vertex_radius": 0.5,
        "boundary_margin": 5,
        "contrast_threshold": 0.1,
        "min_edge_length": 2.0,
        "max_edge_tortuosity": 3.0,
        "max_connection_distance": 5.0,
        "image_shape": (8, 16, 32),
    }

    assert is_ml_curator_ready(None) is False
    assert (
        is_ml_curator_ready(SimpleNamespace(vertex_classifier=None, edge_classifier=None)) is False
    )
    assert (
        is_ml_curator_ready(SimpleNamespace(vertex_classifier=object(), edge_classifier=None))
        is True
    )

    deltas = build_curation_metric_deltas(
        {"Vertices": 10, "Edges": 4},
        {"Vertices": 8, "Edges": 6},
        include_help=True,
    )
    assert deltas == [
        {
            "label": "Vertices",
            "value": 8,
            "delta": -2,
            "help": "Change relative to the pre-curation baseline",
        },
        {
            "label": "Edges",
            "value": 6,
            "delta": 2,
            "help": "Change relative to the pre-curation baseline",
        },
    ]
    deltas_no_help = build_curation_metric_deltas(
        {"Vertices": 10, "Edges": 4},
        {"Vertices": 8, "Edges": 6},
        include_help=False,
    )
    assert all(card["help"] is None for card in deltas_no_help)
