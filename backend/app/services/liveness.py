"""Experimental temporal challenge-response checks.

IMPORTANT: Motion response is not proof of liveness. A replay or a moved photograph
may satisfy these checks. Never convert this result to LIVE or auto-approve attendance.
"""
from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class LivenessObservation:
    status: str
    reason: str
    displacement: float | None = None


def evaluate_head_turn(
    normalized_nose_x: Iterable[float],
    challenge: str,
    *,
    min_displacement: float = 0.08,
    max_displacement: float = 0.45,
) -> LivenessObservation:
    """Check whether nose position moves in the requested direction over time.

    `normalized_nose_x` must be nose-x divided by face-box width for each
    chronologically captured frame. This is a weak motion challenge only.
    """
    values = [float(v) for v in normalized_nose_x]
    if challenge not in {"LEFT", "RIGHT"}:
        return LivenessObservation("INCONCLUSIVE", "Unsupported challenge")
    if len(values) < 5:
        return LivenessObservation("INCONCLUSIVE", "At least five frames are required")
    if any(not 0.0 <= v <= 1.0 for v in values):
        return LivenessObservation("INCONCLUSIVE", "Invalid landmark coordinates")
    displacement = values[-1] - values[0]
    # In image coordinates, turning direction and nose displacement depend on
    # camera mirroring. This helper assumes the caller maps directions correctly.
    passed = (
        displacement <= -min_displacement
        if challenge == "LEFT"
        else displacement >= min_displacement
    )
    if not passed:
        return LivenessObservation(
            "INCONCLUSIVE", "Requested head movement was not observed", displacement
        )
    if abs(displacement) > max_displacement:
        return LivenessObservation(
            "INCONCLUSIVE", "Movement was outside the configured range", displacement
        )
    return LivenessObservation(
        "CHALLENGE_RESPONSE_OBSERVED",
        "Requested motion observed; presentation-attack resistance is NOT established",
        displacement,
    )


def combine_challenges(results: Iterable[LivenessObservation]) -> LivenessObservation:
    items = list(results)
    if len(items) < 2:
        return LivenessObservation("INCONCLUSIVE", "Two distinct challenges are required")
    if any(x.status != "CHALLENGE_RESPONSE_OBSERVED" for x in items):
        return LivenessObservation("INCONCLUSIVE", "One or more challenges were not observed")
    return LivenessObservation(
        "CHALLENGE_RESPONSE_OBSERVED",
        "Motion challenges observed; do not interpret as verified liveness",
    )

# Challenge tokens are signed with the application secret by the API layer.
# This helper deliberately returns an observation, never a LIVE verdict.
