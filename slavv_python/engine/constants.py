from __future__ import annotations

from enum import Enum
from pathlib import Path

PREPROCESS_STAGE = "preprocess"
PIPELINE_STAGES = ["energy", "vertices", "edges", "network"]
TRACKED_RUN_STAGES = [PREPROCESS_STAGE, *PIPELINE_STAGES]
STAGE_WEIGHTS = {
    PREPROCESS_STAGE: 0.05,
    "energy": 0.35,
    "vertices": 0.15,
    "edges": 0.30,
    "network": 0.15,
}
STATUS_PENDING = "pending"
STATUS_RUNNING = "running"
STATUS_COMPLETED = "completed"
STATUS_COMPLETED_TARGET = "completed_target"
STATUS_FAILED = "failed"
STATUS_BLOCKED = "resume_blocked"

# Shared run-directory layout constants.
EXPERIMENT_REFS_DIR = Path("00_Refs")
EXPERIMENT_PARAMS_DIR = Path("01_Params")
METADATA_DIR = Path("99_Metadata")
VALIDATED_PARAMS_PATH = METADATA_DIR / "validated_params.json"
WRITER_LEASE_PATH = METADATA_DIR / "writer_lease.json"

# Protected parity run destination names (never overwrite).
PHASE1_CLAIM_RUN_NAME = "canonical_full_v18"
HISTORICAL_CLAIM_RUN_NAME = "canonical_full_v16"
CROP_GUARD_RUN_NAME = "crop_M_exact_v3"
STRETCH_CROP_DEST_NAME = "crop_M_stretch_engine_v2"
PROTECTED_DEST_NAMES: tuple[str, ...] = (
    PHASE1_CLAIM_RUN_NAME,
    HISTORICAL_CLAIM_RUN_NAME,
    CROP_GUARD_RUN_NAME,
    STRETCH_CROP_DEST_NAME,
)
PROTECTED_DEST_NAME_SET = frozenset(PROTECTED_DEST_NAMES)
CROP_TIF_NAME = "180709_E_crop_M.tif"


class StretchStatus(str, Enum):
    """Authoritative stretch progress / failure taxonomy (KTD5)."""

    STRETCH_NOT_STARTED = "stretch_not_started"
    FLOAT_PATH_BUILDING = "float_path_building"
    INCOMPLETE_INFRA = "incomplete_infra"
    CROP_ENERGY_RUNNING = "crop_energy_running"
    BLOCKED_FLOAT_PATH = "blocked_float_path"
    CROP_ENERGY_PASSED = "crop_energy_passed"
    INCOMPLETE_DISCRETE = "incomplete_discrete"
    FULL_REFUSED = "full_refused"
    FULL_RUNNING = "full_running"
    INCOMPLETE_AT_FULL = "incomplete_at_full"
    STRETCH_COMPLETE = "stretch_complete"


INTERPRET_INCOMPLETE_INFRA = StretchStatus.INCOMPLETE_INFRA.value
