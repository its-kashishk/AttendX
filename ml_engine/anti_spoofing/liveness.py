"""M10 — Presentation-attack decision policy (fail-closed).

This module contains **no heuristic liveness scoring**.  It consumes the output
of a manifest-driven PAD network (wired in by the backend) and applies policy:

* PAD model missing                     -> ``PAD_UNAVAILABLE``
* PAD model present but not evaluated    -> ``PAD_UNVALIDATED``
* validated real score above threshold   -> ``LIVE``
* validated fake score above threshold   -> ``SPOOF_SUSPECTED``
* anything else                          -> ``INCONCLUSIVE``

Only ``LIVE`` may gate automatic attendance, and even then the backend requires
a validated PAD configuration.  A moved photograph or a head-turn challenge is
never sufficient on its own.
"""
from __future__ import annotations

from typing import Callable

from ml_engine import config

PadFn = Callable[[object, list[int]], dict]
PadStatusFn = Callable[[], dict]


class LivenessDetector:
    name = "presentation-attack-detection-policy"

    def __init__(self, pad: PadFn | None = None, pad_status: PadStatusFn | None = None):
        self.pad = pad
        self.pad_status_fn = pad_status or (lambda: {
            "state": "unavailable", "validated": False,
            "message": "No PAD model configured",
        })

    def status(self) -> dict:
        try:
            return dict(self.pad_status_fn())
        except Exception as exc:  # pragma: no cover - defensive
            return {"state": "unavailable", "validated": False,
                    "message": f"PAD status probe failed: {type(exc).__name__}"}

    def predict(self, frame, bbox) -> dict:
        if self.pad is None:
            return {"status": "PAD_UNAVAILABLE", "validated": False,
                    "reason": "No PAD model is configured; liveness is not established"}
        try:
            result = self.pad(frame, bbox)
        except Exception as exc:
            return {"status": "PAD_UNAVAILABLE", "validated": False,
                    "reason": f"PAD inference failed: {type(exc).__name__}"}
        if not isinstance(result, dict):
            return {"status": "PAD_UNAVAILABLE", "validated": False, "reason": "PAD returned no result"}
        if result.get("status") == "PAD_MODEL_UNAVAILABLE":
            return {"status": "PAD_UNAVAILABLE", "validated": False,
                    "reason": result.get("reason") or "PAD model unavailable"}
        if result.get("status") == "PAD_MODEL_UNVALIDATED":
            return {"status": "PAD_UNVALIDATED", "validated": False,
                    "reason": result.get("reason") or "PAD model is not verified for inference"}
        if result.get("status") == "PAD_INFERENCE_ERROR":
            return {"status": "INCONCLUSIVE", "validated": False,
                    "reason": result.get("reason") or "PAD inference failed"}
        if result.get("status") != "PAD_SCORE_UNVALIDATED":
            return {"status": "INCONCLUSIVE", "validated": False, "pad": result,
                    "reason": "PAD returned an unrecognised result"}
        status = self.status()
        validated = bool(status.get("validated")) and bool(result.get("validated")) and config.PAD_VALIDATED
        real = result.get("bona_fide_score")
        fake = result.get("spoof_score")
        payload = {"validated": validated, "pad": result, "bona_fide_score": real, "spoof_score": fake}
        if not validated:
            return {**payload, "status": "PAD_UNVALIDATED",
                    "reason": "PAD scores are advisory until a local evaluation is documented"}
        try:
            real = float(real)
            fake = float(fake)
        except (TypeError, ValueError):
            return {**payload, "status": "INCONCLUSIVE", "reason": "PAD scores are not numeric"}
        if real >= config.PAD_REAL_THRESHOLD and fake <= config.PAD_FAKE_THRESHOLD:
            return {**payload, "status": "LIVE", "reason": "PAD accepted"}
        if fake >= config.PAD_REAL_THRESHOLD:
            return {**payload, "status": "SPOOF_SUSPECTED", "reason": "PAD classified the crop as a presentation attack"}
        return {**payload, "status": "INCONCLUSIVE", "reason": "PAD score is between the configured thresholds"}
