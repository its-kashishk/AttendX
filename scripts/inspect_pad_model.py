"""Reproducible structural inspection of a supplied ONNX artifact.

This tool answers only structural questions: checksum, IR/opset, inputs/outputs,
operators, runtime compatibility and raw numeric behaviour on *synthetic*
tensors.  It does not, and cannot, prove that a model performs face
anti-spoofing, and synthetic tensors are never accuracy evidence.

Examples (run from the repository root, using the backend virtualenv):

    python scripts/inspect_pad_model.py
    python scripts/inspect_pad_model.py --json
    python scripts/inspect_pad_model.py --tensor random --seed 7
    python scripts/inspect_pad_model.py --image face.jpg \
        --input-size 128 --color BGR --scale 0.0039215686 \
        --mean 0 0 0 --std 1 1 1

The last form applies an explicit, *unverified* preprocessing so a human can see
raw outputs.  It is not an evaluation and must not be cited as one.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DEFAULT_MODEL = Path(os.getenv("PAD_MODEL_PATH") or ROOT / "ml_engine/checkpoints/pad_model.onnx")
DEFAULT_MANIFEST = Path(os.getenv("PAD_MODEL_MANIFEST") or str(DEFAULT_MODEL) + ".json")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def onnx_details(path: Path) -> dict:
    try:
        import onnx
        from onnx import TensorProto, numpy_helper
    except ImportError:
        return {"available": False,
                "note": "The optional 'onnx' package is not installed; install backend/requirements-dev.txt for IR/opset/checker details."}

    model = onnx.load(str(path), load_external_data=False)
    graph = model.graph
    elem = {value: name for name, value in TensorProto.DataType.items()}

    def describe(value_info):
        tensor = value_info.type.tensor_type
        dims = []
        for dim in tensor.shape.dim:
            if dim.HasField("dim_value"):
                dims.append(dim.dim_value)
            elif dim.HasField("dim_param"):
                dims.append(f"?{dim.dim_param}")
            else:
                dims.append("?")
        return {"name": value_info.name, "elem_type": elem.get(tensor.elem_type, str(tensor.elem_type)),
                "dims": dims}

    ops = {}
    for node in graph.node:
        ops[node.op_type] = ops.get(node.op_type, 0) + 1
    initializers = 0
    weight_bytes = 0
    for initializer in graph.initializer:
        initializers += 1
        weight_bytes += numpy_helper.to_array(initializer).nbytes
    try:
        onnx.checker.check_model(str(path))
        checker = "PASS"
    except Exception as exc:  # noqa: BLE001 - report exact failure text
        checker = f"FAIL: {type(exc).__name__}: {exc}"
    return {
        "available": True,
        "ir_version": model.ir_version,
        "opset_imports": [{"domain": op.domain or "ai.onnx", "version": op.version}
                          for op in model.opset_import],
        "producer_name": model.producer_name or None,
        "producer_version": model.producer_version or None,
        "domain": model.domain or None,
        "model_version": model.model_version,
        "doc_string": model.doc_string or None,
        "metadata": {item.key: item.value for item in model.metadata_props},
        "inputs": [describe(item) for item in graph.input],
        "outputs": [describe(item) for item in graph.output],
        "operator_counts": dict(sorted(ops.items())),
        "node_count": len(graph.node),
        "initializer_count": initializers,
        "initializer_bytes": weight_bytes,
        "external_initializers": [item.name for item in graph.initializer
                                  if item.data_location == TensorProto.EXTERNAL],
        "checker": checker,
    }


def structural_inference(path: Path, mode: str, seed: int) -> dict:
    import numpy as np
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    options.intra_op_num_threads = 1
    session = ort.InferenceSession(str(path), sess_options=options, providers=["CPUExecutionProvider"])
    inputs = [{"name": item.name, "type": item.type, "shape": list(item.shape)}
              for item in session.get_inputs()]
    outputs = [{"name": item.name, "type": item.type, "shape": list(item.shape)}
               for item in session.get_outputs()]
    feeds = {}
    rng = np.random.default_rng(seed)
    for item in session.get_inputs():
        shape = [dim if isinstance(dim, int) and dim > 0 else 1 for dim in item.shape]
        if item.type == "tensor(float)":
            if mode == "zeros":
                feeds[item.name] = np.zeros(shape, dtype=np.float32)
            elif mode == "ones":
                feeds[item.name] = np.ones(shape, dtype=np.float32)
            else:
                feeds[item.name] = rng.random(shape, dtype=np.float32)
        elif item.type == "tensor(float16)":
            feeds[item.name] = np.zeros(shape, dtype=np.float16)
        elif item.type == "tensor(uint8)":
            feeds[item.name] = np.zeros(shape, dtype=np.uint8)
        else:
            raise RuntimeError(f"unsupported input type for structural inference: {item.type}")
    raw = session.run(None, feeds)
    results = []
    for meta, tensor in zip(session.get_outputs(), raw):
        array = np.asarray(tensor)
        flat = array.reshape(-1)
        entry = {"name": meta.name, "shape": list(array.shape), "dtype": str(array.dtype),
                 "finite": bool(np.isfinite(flat).all()) if np.issubdtype(array.dtype, np.floating) else True,
                 "first_values": [round(float(v), 6) for v in flat[:10]]}
        if np.issubdtype(array.dtype, np.floating) and flat.size:
            entry["min"] = round(float(flat.min()), 6)
            entry["max"] = round(float(flat.max()), 6)
            if flat.size == 2:
                shifted = np.exp(flat.astype(np.float64) - float(flat.max()))
                entry["softmax_two_class"] = [round(float(v), 6) for v in shifted / shifted.sum()]
        results.append(entry)
    return {"input_mode": mode, "seed": seed, "runtime_inputs": inputs,
            "runtime_outputs": outputs, "results": results,
            "warning": "Synthetic tensors test structure/runtime only. They are not performance or PAD evidence."}


def image_inference(path: Path, image_path: Path, args) -> dict:
    import cv2
    import numpy as np

    from ml_engine.anti_spoofing.preprocess import PreprocessSpec, to_tensor

    spec = PreprocessSpec(input_size=args.input_size, layout=args.layout, color=args.color,
                          scale=args.scale, mean=tuple(args.mean), std=tuple(args.std))
    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError(f"not a decodable image: {image_path}")
    tensor = to_tensor(image, spec)
    import onnxruntime as ort
    session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    meta = session.get_inputs()[0]
    raw = session.run(None, {meta.name: tensor})[0]
    values = np.asarray(raw, dtype=np.float64).reshape(-1)
    out = {"image": str(image_path), "preprocessing": spec.as_dict(),
           "preprocessing_verified": False, "raw_output": [round(float(v), 6) for v in values]}
    if values.size == 2:
        shifted = np.exp(values - values.max())
        out["softmax_two_class"] = [round(float(v), 6) for v in shifted / shifted.sum()]
    out["warning"] = ("Explicit but UNVERIFIED preprocessing. Raw numbers only; class order and "
                      "meaning are unknown, so no LIVE/SPOOF label is produced.")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("model", nargs="?", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--tensor", choices=["zeros", "ones", "random"], default="zeros")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--image", type=Path, help="optional image for raw output with explicit preprocessing")
    parser.add_argument("--input-size", type=int, default=128)
    parser.add_argument("--layout", choices=["NCHW", "NHWC"], default="NCHW")
    parser.add_argument("--color", choices=["BGR", "RGB"], default="BGR")
    parser.add_argument("--scale", type=float, default=1.0 / 255.0)
    parser.add_argument("--mean", type=float, nargs=3, default=[0.0, 0.0, 0.0])
    parser.add_argument("--std", type=float, nargs=3, default=[1.0, 1.0, 1.0])
    args = parser.parse_args()

    if not args.model.is_file():
        print(f"ERROR: model file not found: {args.model}", file=sys.stderr)
        return 2

    report = {
        "path": str(args.model.resolve()),
        "size_bytes": args.model.stat().st_size,
        "sha256": sha256(args.model),
    }
    report["onnx"] = onnx_details(args.model)
    try:
        report["runtime"] = structural_inference(args.model, args.tensor, args.seed)
    except Exception as exc:  # noqa: BLE001 - report exact failure text
        report["runtime"] = {"error": f"{type(exc).__name__}: {exc}"}

    manifest = None
    if args.manifest.is_file():
        try:
            manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
            manifest["_manifest_sha256_matches"] = (
                str((manifest.get("artifact") or {}).get("sha256") or "").lower() == report["sha256"].lower()
            )
        except Exception as exc:  # noqa: BLE001
            manifest = {"error": f"{type(exc).__name__}: {exc}"}
    report["manifest"] = manifest

    if args.image:
        try:
            report["image_inference"] = image_inference(args.model, args.image, args)
        except Exception as exc:  # noqa: BLE001
            report["image_inference"] = {"error": f"{type(exc).__name__}: {exc}"}

    report["semantic_conclusion"] = (
        "UNPROVEN. Structural validity does not establish that this is a face anti-spoofing model, "
        "nor its preprocessing or class order. PAD must remain unvalidated until independently verified "
        "and evaluated on consented presentation-attack data."
    )

    if args.json:
        print(json.dumps(report, indent=2))
        return 0

    print("=" * 72)
    print("FILE")
    print("=" * 72)
    print(f"path       : {report['path']}")
    print(f"size_bytes : {report['size_bytes']}")
    print(f"sha256     : {report['sha256']}")

    onnx_info = report["onnx"]
    print("\n" + "=" * 72)
    print("ONNX METADATA / GRAPH")
    print("=" * 72)
    if onnx_info.get("available"):
        print(f"ir_version      : {onnx_info['ir_version']}")
        print(f"opset_imports   : {onnx_info['opset_imports']}")
        print(f"producer        : {onnx_info.get('producer_name')} {onnx_info.get('producer_version') or ''}".rstrip())
        print(f"domain          : {onnx_info.get('domain')}")
        print(f"doc_string      : {onnx_info.get('doc_string')}")
        print(f"metadata        : {onnx_info.get('metadata')}")
        print(f"inputs          : {onnx_info['inputs']}")
        print(f"outputs         : {onnx_info['outputs']}")
        print(f"operators       : {onnx_info['operator_counts']}")
        print(f"nodes           : {onnx_info['node_count']}")
        print(f"initializers    : {onnx_info['initializer_count']} ({onnx_info['initializer_bytes']} bytes)")
        print(f"external data   : {onnx_info['external_initializers'] or 'none'}")
        print(f"onnx checker    : {onnx_info['checker']}")
    else:
        print(onnx_info["note"])

    runtime = report["runtime"]
    print("\n" + "=" * 72)
    print("ONNX RUNTIME (CPU)")
    print("=" * 72)
    if "error" in runtime:
        print(f"ERROR: {runtime['error']}")
    else:
        print(f"inputs  : {runtime['runtime_inputs']}")
        print(f"outputs : {runtime['runtime_outputs']}")
        print(f"synthetic tensor: {runtime['input_mode']} (seed {runtime['seed']})")
        for entry in runtime["results"]:
            print(f"  {entry['name']}: shape={entry['shape']} dtype={entry['dtype']} finite={entry['finite']}")
            print(f"    first values: {entry['first_values']}")
            if "softmax_two_class" in entry:
                print(f"    softmax (index order as stored): {entry['softmax_two_class']}")
        print(f"  NOTE: {runtime['warning']}")

    if manifest is not None:
        print("\n" + "=" * 72)
        print("SIDECAR MANIFEST")
        print("=" * 72)
        if "error" in manifest:
            print(f"ERROR: {manifest['error']}")
        else:
            flags = {
                "sha256_matches": manifest.get("_manifest_sha256_matches"),
                "preprocessing_verified": (manifest.get("preprocessing") or {}).get("verified"),
                "class_mapping_verified": (manifest.get("class_mapping") or {}).get("verified"),
                "evaluation_accepted": (manifest.get("evaluation") or {}).get("accepted"),
                "deployment_approved": (manifest.get("deployment") or {}).get("approved"),
                "provenance_status": (manifest.get("provenance") or {}).get("status"),
            }
            print(json.dumps(flags, indent=2))
    else:
        print("\nNo accessible sidecar manifest was found next to the model.")

    if "image_inference" in report:
        print("\n" + "=" * 72)
        print("IMAGE INFERENCE (EXPLICIT UNVERIFIED PREPROCESSING)")
        print("=" * 72)
        print(json.dumps(report["image_inference"], indent=2))

    print("\n" + "=" * 72)
    print("CONCLUSION")
    print("=" * 72)
    print(report["semantic_conclusion"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
