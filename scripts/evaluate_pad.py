"""Run a reproducible PAD evaluation and write a hash-pinnable report.

This tool refuses to run on synthetic data unless explicitly allowed, refuses
identity-leaking datasets, and never writes an approval.  A human approving the
result must create ``backend/calibration/pad_validation.json`` bound to the
report's SHA-256.

Example (after collecting consented data and scores):

    python scripts/evaluate_pad.py \
        --dataset-manifest evaluation/pad_dataset.json \
        --scores evaluation/pad_scores.jsonl \
        --output evaluation/pad_evaluation_report.json \
        --target-bpcer 0.01
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ml_engine.anti_spoofing.evaluation import (EvaluationError, class_mapping_fingerprint,
                                                 evaluate, normalize_criteria, sha256_file,
                                                 write_report)
from ml_engine.anti_spoofing.preprocess import PreprocessSpec, PreprocessSpecError


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset-manifest", type=Path, required=True)
    parser.add_argument("--scores", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", type=Path,
                        default=ROOT / "ml_engine/checkpoints/pad_model.onnx")
    parser.add_argument("--model-manifest", type=Path, default=None,
                        help="model sidecar manifest (default: <model>.json)")
    parser.add_argument("--threshold-method", choices=["target_bpcer", "eer", "fixed"],
                        default="target_bpcer")
    parser.add_argument("--target-bpcer", type=float, default=0.01)
    parser.add_argument("--fixed-threshold", type=float, default=None)
    parser.add_argument("--error-policy", choices=["fail_closed", "exclude"],
                        default="fail_closed")
    parser.add_argument("--bootstrap-resamples", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=20261214)
    parser.add_argument("--criteria", type=Path, default=None,
                        help="JSON file with explicit, versioned institutional criteria")
    parser.add_argument("--criteria-version", default="example-unapproved",
                        help="identifier for the example criteria used when --criteria is absent")
    parser.add_argument("--max-apcer", type=float, default=0.05)
    parser.add_argument("--max-bpcer", type=float, default=0.05)
    parser.add_argument("--max-acer", type=float, default=0.05)
    parser.add_argument("--min-roc-auc", type=float, default=0.90)
    parser.add_argument("--max-per-attack-apcer", type=float, default=0.05)
    parser.add_argument("--min-identities", type=int, default=1)
    parser.add_argument("--min-bona-fide", type=int, default=1)
    parser.add_argument("--min-attack", type=int, default=1)
    parser.add_argument("--min-attack-types", type=int, default=1)
    parser.add_argument("--allow-synthetic", action="store_true",
                        help="allow a synthetic self-test dataset (never deployment evidence)")
    parser.add_argument("--force", action="store_true", help="overwrite an existing report")
    args = parser.parse_args()

    if args.output.exists() and not args.force:
        print(f"ERROR: refusing to overwrite {args.output}; pass --force", file=sys.stderr)
        return 2
    if not args.dataset_manifest.is_file():
        print(f"ERROR: dataset manifest not found: {args.dataset_manifest}", file=sys.stderr)
        return 2
    if not args.scores.is_file():
        print(f"ERROR: scores file not found: {args.scores}", file=sys.stderr)
        return 2
    if not args.model.is_file():
        print(f"ERROR: model not found: {args.model}", file=sys.stderr)
        return 2
    if args.allow_synthetic:
        print("WARNING: --allow-synthetic is set; this is a self-test, not PAD evidence.",
              file=sys.stderr)

    model = {"filename": args.model.name, "sha256": sha256_file(args.model),
             "size_bytes": args.model.stat().st_size}
    model_manifest = args.model_manifest or Path(str(args.model) + ".json")
    if model_manifest.is_file():
        try:
            sidecar = json.loads(model_manifest.read_text(encoding="utf-8"))
            if not isinstance(sidecar, dict):
                raise ValueError("model manifest must be a JSON object")
            pinned = sidecar.get("artifact") or {}
            if str(pinned.get("sha256") or "").lower() != model["sha256"]:
                raise ValueError("model manifest artifact.sha256 does not match the model")
            if pinned.get("size_bytes") is not None \
                    and int(pinned["size_bytes"]) != model["size_bytes"]:
                raise ValueError("model manifest artifact.size_bytes does not match the model")
            spec = PreprocessSpec.from_manifest(sidecar.get("preprocessing") or {},
                                                require_verified=True)
            model["preprocessing"] = {**spec.as_dict(), "fingerprint": spec.fingerprint}
            mapping = dict(sidecar.get("class_mapping") or {})
            mapping["output_kind"] = str((sidecar.get("output") or {}).get("kind") or "")
            model["class_mapping"] = {
                "fingerprint": class_mapping_fingerprint(mapping),
                "output_kind": mapping["output_kind"],
            }
            model["provenance_status"] = str((sidecar.get("provenance") or {}).get("status") or "")
        except (OSError, ValueError, KeyError, PreprocessSpecError) as exc:
            print(f"ERROR: model manifest is unusable: {exc}", file=sys.stderr)
            return 3
    elif args.model_manifest is not None:
        print(f"ERROR: model manifest not found: {model_manifest}", file=sys.stderr)
        return 2
    else:
        print("WARNING: model sidecar manifest not found; preprocessing evidence is absent.",
              file=sys.stderr)

    if args.criteria is not None:
        try:
            criteria = normalize_criteria(json.loads(args.criteria.read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            print(f"ERROR: acceptance criteria are unusable: {exc}", file=sys.stderr)
            return 2
        if criteria is None:
            print("ERROR: criteria file is empty; no acceptance decision is possible.",
                  file=sys.stderr)
            return 2
    else:
        criteria = {
            "version": args.criteria_version,
            "max_apcer": args.max_apcer,
            "max_bpcer": args.max_bpcer,
            "max_acer": args.max_acer,
            "min_roc_auc": args.min_roc_auc,
            "max_per_attack_apcer": args.max_per_attack_apcer,
            "min_identities": args.min_identities,
            "min_bona_fide": args.min_bona_fide,
            "min_attack": args.min_attack,
            "min_attack_types": args.min_attack_types,
        }
    try:
        report = evaluate(
            args.dataset_manifest,
            args.scores,
            threshold_method=args.threshold_method,
            target_bpcer=args.target_bpcer,
            fixed_threshold=args.fixed_threshold,
            error_policy=args.error_policy,
            bootstrap_resamples=args.bootstrap_resamples,
            seed=args.seed,
            model=model,
            criteria=criteria,
        )
    except EvaluationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 3
    if report["synthetic"] and not args.allow_synthetic:
        print("ERROR: synthetic datasets require --allow-synthetic and are never "
              "deployment evidence.", file=sys.stderr)
        return 3

    metrics = report["metrics"]
    checks = report["acceptance"]["checks"]
    report_sha = write_report(report, args.output)

    print("=" * 72)
    print("PAD EVALUATION")
    print("=" * 72)
    print(f"model sha256     : {model['sha256']}")
    print(f"dataset manifest : {args.dataset_manifest} ({report['dataset']['manifest_sha256']})")
    print(f"scores           : {args.scores} ({report['scores']['sha256']})")
    print(f"threshold        : {report['threshold']['value']} "
          f"({report['threshold']['method']})")
    print(f"APCER            : {metrics['apcer']:.4%}")
    print(f"BPCER            : {metrics['bpcer']:.4%}")
    print(f"ACER             : {metrics['acer']:.4%}")
    print(f"ROC-AUC          : {metrics['roc_auc']}")
    print(f"per-attack APCER : {json.dumps({k: v['apcer'] for k, v in metrics['per_attack'].items()})}")
    print(f"acceptance       : {report['acceptance']['passed']} ({checks})")
    for warning in report["warnings"]:
        print(f"WARNING          : {warning}")
    print(f"report           : {args.output}")
    print(f"report sha256    : {report_sha}")
    print("\nThis report is evidence for human approval, not an approval.")
    return 0 if report["acceptance"]["passed"] else 4


if __name__ == "__main__":
    raise SystemExit(main())
