"""Fail-closed ONNX Runtime adapter for a presentation-attack-detection network.

The supplied ``pad_model.onnx`` is treated as an untrusted artifact until *all*
of the following are documented in its sidecar manifest:

* artifact SHA-256 match (verified here),
* exact input/output names, dtypes and shapes (verified here against ORT),
* preprocessing (colour order, size, scale, mean, std, layout),
* class index mapping and output kind (logits vs probabilities),
* provenance/licence,
* an evaluation report whose SHA-256 is pinned and whose acceptance is recorded.

Only then may the adapter produce advisory scores, and even those remain
``PAD_SCORE_UNVALIDATED`` unless deployment approval is also recorded.  The
policy layer (``ml_engine/anti_spoofing/liveness.py``) additionally requires
``PAD_VALIDATED=1`` before it can ever return ``LIVE``.  A failed PAD check can
never authorise attendance.

The supplied artifact is now bound to FaceNox v1.0.0: its provenance,
preprocessing and class mapping are verified against the upstream release and
inference source.  Evaluation and deployment approval are still outstanding, so
the manifest's ``evaluation.accepted`` and ``deployment.approved`` remain false
and the application keeps returning ``PAD_UNAVAILABLE``/``PAD_UNVALIDATED``.
The model can still be inspected offline with ``scripts/inspect_pad_model.py``.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import numpy as np

from ml_engine.anti_spoofing.preprocess import (PreprocessSpec, PreprocessSpecError, crop_face,
                                                softmax, to_tensor)

ROOT = Path(__file__).resolve().parents[3]


def _configured_path(variable: str, default: Path) -> Path:
    raw = os.getenv(variable)
    if not raw:
        return default
    candidate = Path(raw)
    if candidate.is_absolute():
        return candidate
    candidates = [
        (Path.cwd() / candidate).resolve(),
        (ROOT / candidate).resolve(),
        (ROOT / "backend" / candidate).resolve(),
    ]
    return next((item for item in candidates if item.exists()), candidates[0])


MODEL_PATH = _configured_path("PAD_MODEL_PATH", ROOT / "ml_engine/checkpoints/pad_model.onnx")
MANIFEST_PATH = _configured_path("PAD_MODEL_MANIFEST", Path(str(MODEL_PATH) + ".json"))

_session = None
_manifest = None
_load_error = None
_checked_signature = None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _shape(value: object) -> list:
    if not isinstance(value, list) or not value:
        raise ValueError("tensor shape must be a non-empty list")
    return value


def _static_shape(shape: list) -> list:
    """Drop a dynamic batch dimension for comparison with the manifest."""
    out = []
    for index, dim in enumerate(shape):
        if isinstance(dim, int) and dim > 0:
            out.append(dim)
        elif index == 0:
            out.append(1)
        else:
            raise ValueError(f"non-batch dimension is dynamic: {shape}")
    return out


def _validate_graph(session, manifest: dict) -> dict:
    inputs = session.get_inputs()
    outputs = session.get_outputs()
    if len(inputs) != 1:
        raise ValueError(f"PAD model must expose exactly one input, found {len(inputs)}")
    if len(outputs) != 1:
        raise ValueError(f"PAD model must expose exactly one output, found {len(outputs)}")

    spec_in = manifest["input"]
    spec_out = manifest["output"]
    got_in, got_out = inputs[0], outputs[0]
    if got_in.name != spec_in["name"] or got_out.name != spec_out["name"]:
        raise ValueError(f"unexpected tensor names: input={got_in.name!r} output={got_out.name!r}")
    if got_in.type != "tensor(float)" or got_out.type != "tensor(float)":
        raise ValueError(f"unexpected tensor dtypes: input={got_in.type} output={got_out.type}")
    if _static_shape(list(got_in.shape)) != _shape(spec_in["shape"]):
        raise ValueError(f"input shape {got_in.shape} does not match manifest {spec_in['shape']}")
    if _static_shape(list(got_out.shape)) != _shape(spec_out["shape"]):
        raise ValueError(f"output shape {got_out.shape} does not match manifest {spec_out['shape']}")
    return {
        "input": {"name": got_in.name, "type": got_in.type, "shape": _static_shape(list(got_in.shape))},
        "output": {"name": got_out.name, "type": got_out.type, "shape": _static_shape(list(got_out.shape))},
    }


def _load(raise_errors: bool = True):
    global _session, _manifest, _load_error, _checked_signature
    signature = (str(MODEL_PATH), str(MANIFEST_PATH))
    if _session is not None and _checked_signature == signature:
        return _session, _manifest
    try:
        if not MODEL_PATH.is_file() or not MANIFEST_PATH.is_file():
            raise RuntimeError("PAD_MODEL_UNAVAILABLE: configure PAD_MODEL_PATH and PAD_MODEL_MANIFEST")
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict):
            raise ValueError("PAD manifest must be a JSON object")
        artifact = manifest.get("artifact") or {}
        expected = str(artifact.get("sha256") or "").lower()
        if len(expected) != 64:
            raise ValueError("PAD manifest must pin a 64-hex artifact.sha256")
        actual = _sha256(MODEL_PATH).lower()
        if actual != expected:
            raise ValueError(f"PAD model checksum mismatch (expected {expected}, got {actual})")

        import onnxruntime as ort

        options = ort.SessionOptions()
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        options.intra_op_num_threads = 1
        session = ort.InferenceSession(str(MODEL_PATH), sess_options=options,
                                       providers=["CPUExecutionProvider"])
        graph = _validate_graph(session, manifest)
        manifest["_graph"] = graph
        # Preprocessing is validated now so a malformed spec fails at load time.
        if bool((manifest.get("preprocessing") or {}).get("verified")):
            spec = PreprocessSpec.from_manifest(manifest.get("preprocessing") or {}, require_verified=True)
            shape = list(manifest["input"]["shape"])
            if spec.layout == "NCHW":
                if len(shape) != 4 or shape[1] != 3 or shape[3] != spec.input_size:
                    raise ValueError(f"preprocessing spec {spec.as_dict()} does not match input shape {shape}")
            elif spec.layout == "NHWC":
                if len(shape) != 4 or shape[3] != 3 or shape[1] != spec.input_size:
                    raise ValueError(f"preprocessing spec {spec.as_dict()} does not match input shape {shape}")
        _session, _manifest, _load_error = session, manifest, None
        _checked_signature = signature
        return _session, _manifest
    except Exception as exc:
        _load_error = f"{type(exc).__name__}: {exc}"[:240]
        _session, _manifest, _checked_signature = None, None, None
        if raise_errors:
            raise RuntimeError(f"PAD_MODEL_UNAVAILABLE: {_load_error}") from exc
        return None, None


def _flags(manifest: dict) -> dict:
    prep = manifest.get("preprocessing") or {}
    classes = manifest.get("class_mapping") or {}
    deployment = manifest.get("deployment") or {}
    evaluation = manifest.get("evaluation") or {}
    provenance = manifest.get("provenance") or {}
    return {
        "preprocessing_verified": bool(prep.get("verified")),
        "class_mapping_verified": bool(classes.get("verified")),
        "evaluation_accepted": bool(evaluation.get("accepted")),
        "deployment_approved": bool(deployment.get("approved")),
        "provenance_status": str(provenance.get("status") or "UNKNOWN"),
    }


def _validation_summary() -> dict:
    """Return the hash-bound PAD validation artifact state (fail-closed)."""
    try:
        from app.services import pad_validation

        result = pad_validation.status()
        return {key: result.get(key) for key in
                ("state", "valid", "reason_code", "reason", "path")}
    except Exception as exc:  # pragma: no cover - defensive
        return {
            "state": "unavailable",
            "valid": False,
            "reason_code": "PAD_VALIDATION_UNAVAILABLE",
            "reason": f"PAD validation status probe failed: {type(exc).__name__}",
            "path": None,
        }


def status() -> dict:
    configured = MODEL_PATH.is_file() and MANIFEST_PATH.is_file()
    base = {
        "state": "unavailable",
        "provider": "ONNX Runtime CPU",
        "model_file": MODEL_PATH.name,
        "manifest_file": MANIFEST_PATH.name,
        "validated": False,
        "preprocessing_verified": False,
        "class_mapping_verified": False,
        "evaluation_accepted": False,
        "deployment_approved": False,
        "provenance_status": "UNKNOWN",
        "model_sha256": None,
        "sha256_match": False,
        "io": None,
        "message": "No PAD artifact and manifest configured; spoof resistance is not established.",
    }
    if not configured:
        return base
    session, manifest = _load(raise_errors=False)
    if session is None or manifest is None:
        base.update({"state": "error", "message": f"PAD artifact could not be loaded: {_load_error}"})
        return base
    flags = _flags(manifest)
    artifact = manifest.get("artifact") or {}
    # A manifest's own approval flags are necessary but not sufficient: the
    # exact model must also be covered by a valid, hash-bound validation
    # artifact.  Missing/invalid artifacts keep the adapter unvalidated.
    validation = _validation_summary()
    validated = (flags["preprocessing_verified"] and flags["class_mapping_verified"]
                 and flags["evaluation_accepted"] and flags["deployment_approved"]
                 and flags["provenance_status"] in {"VERIFIED", "DOCUMENTED"}
                 and bool(validation.get("valid")))
    base.update(flags)
    base.update({
        "state": "validated" if validated else "configured_unvalidated",
        "validated": validated,
        "model_sha256": str(artifact.get("sha256")).lower(),
        "sha256_match": True,
        "io": manifest.get("_graph"),
        "pad_validation": validation,
        "message": ("PAD artifact is structurally verified, evaluated and deployment-approved."
                    if validated else
                    "PAD artifact is loaded but not deployment-approved; spoof resistance is not established."),
    })
    return base


def inspect_face(frame, box) -> dict:
    """Return PAD scores, or an explicit non-LIVE state.

    Genuine ONNX inference runs only when artifact integrity, preprocessing and
    class mapping are verified. Scores remain ``PAD_SCORE_UNVALIDATED`` unless a
    hash-bound evaluation/approval/validation artifact also validates deployment.
    Advisory scores must never be translated into LIVE/automatic attendance.
    """
    try:
        session, manifest = _load()
    except Exception as exc:
        return {"status": "PAD_MODEL_UNAVAILABLE", "reason": str(exc)[:180], "validated": False}

    flags = _flags(manifest)
    if not flags["preprocessing_verified"] or not flags["class_mapping_verified"]:
        return {
            "status": "PAD_MODEL_UNVALIDATED",
            "validated": False,
            "reason": ("PAD preprocessing and/or class mapping are not verified for this artifact; "
                       "scores are not produced."),
        }

    try:
        spec = PreprocessSpec.from_manifest(manifest["preprocessing"], require_verified=True)
        crop = crop_face(frame, box, spec)
        tensor = to_tensor(crop, spec)
        spec_in = manifest["input"]
        output_name = manifest["output"]["name"]
        raw = session.run([output_name], {spec_in["name"]: tensor})[0]
    except (PreprocessSpecError, ValueError) as exc:
        return {"status": "PAD_INFERENCE_ERROR", "validated": False, "reason": str(exc)[:180]}
    except Exception as exc:  # pragma: no cover - runtime-specific failures
        return {"status": "PAD_INFERENCE_ERROR", "validated": False,
                "reason": f"PAD inference failed: {type(exc).__name__}"}

    try:
        values = np.asarray(raw, dtype=np.float64).reshape(-1)
        if values.size != 2:
            raise ValueError(f"PAD output must contain exactly two values, got {values.size}")
        if not np.isfinite(values).all():
            raise ValueError("PAD output contains NaN or infinity")
        classes = manifest.get("class_mapping") or {}
        try:
            real_index = int(classes["real_class_index"])
            fake_index = int(classes["fake_class_index"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("PAD class indices are not configured") from exc
        if real_index == fake_index or min(real_index, fake_index) < 0 or max(real_index, fake_index) >= 2:
            raise ValueError("PAD class indices must be distinct values in [0, 1]")
        kind = str((manifest.get("output") or {}).get("kind") or "logits").lower()
        if kind in {"logits", "raw"}:
            probs = softmax(values)
        elif kind in {"probabilities", "probs", "softmax"}:
            probs = values
            if (probs < -1e-6).any() or (probs > 1 + 1e-6).any():
                raise ValueError("PAD output is not a probability vector")
            total = probs.sum()
            if not np.isfinite(total) or abs(total - 1.0) > 1e-3:
                raise ValueError("PAD probabilities do not sum to 1")
        else:
            raise ValueError(f"unsupported PAD output kind {kind!r}")
        return {
            "status": "PAD_SCORE_UNVALIDATED",
            "bona_fide_score": round(float(probs[real_index]), 6),
            "spoof_score": round(float(probs[fake_index]), 6),
            "raw_output": [round(float(v), 6) for v in values],
            "output_kind": kind,
            "validated": False,
            "evaluation_accepted": bool(flags.get("evaluation_accepted")),
            "deployment_approved": bool(flags.get("deployment_approved")),
            "message": ("Model-derived advisory score only. PAD is not evaluated/approved for "
                        "attendance; this score must not be treated as LIVE/validated."),
        }
    except ValueError as exc:
        return {"status": "PAD_INFERENCE_ERROR", "validated": False, "reason": str(exc)[:180]}


def reset() -> None:
    """Drop the cached session (tests or a configuration change)."""
    global _session, _manifest, _load_error, _checked_signature
    _session = _manifest = _load_error = _checked_signature = None
