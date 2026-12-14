"""Numerical parity against the vendored FaceNox v1.0.0 inference pipeline.

The supplied ``pad_model.onnx`` is byte-identical to the upstream v1.0.0
``best_model.onnx`` release asset.  These tests prove that
``ml_engine.anti_spoofing.preprocess`` reproduces the upstream *inference*
preprocessing exactly, not merely approximately:

* 1.5x square crop around the detector box with ``BORDER_REFLECT_101`` padding,
* aspect-preserving letterbox to 128x128,
* ``INTER_LANCZOS4`` when enlarging, ``INTER_AREA`` otherwise,
* BGR frame -> RGB channels, float32 / 255, HWC -> CHW, batch of one.

The upstream fixture is vendored verbatim from tag ``v1.0.0`` (commit
``b3beb74c546b0bbf98bfe361c7ef0a94832509eb``),
``src/inference/preprocess.py``.  Production code never imports it.
"""
import json

import numpy as np
import pytest

from ml_engine.anti_spoofing.preprocess import (PreprocessSpec, crop_face, to_tensor)
from ml_engine import config as ml_config
from ml_engine.tests.fixtures.facenox_v1_0_0_preprocess import (crop as upstream_crop,
                                                                 preprocess as upstream_preprocess)


def _spec() -> PreprocessSpec:
    return PreprocessSpec(
        input_size=128,
        layout="NCHW",
        color="RGB",
        scale=1.0 / 255.0,
        mean=(0.0, 0.0, 0.0),
        std=(1.0, 1.0, 1.0),
        resize_mode="LETTERBOX",
        interpolation="AUTO",
        border="REFLECT101",
        crop_expansion=1.5,
        crop_square=True,
    )


def _upstream(frame_bgr, box):
    """Run the vendored upstream pipeline for an ``(x, y, w, h)`` box."""
    x, y, w, h = box
    rgb = frame_bgr[:, :, ::-1]
    cropped = upstream_crop(rgb, (x, y, x + w, y + h), 1.5)
    return upstream_preprocess(cropped, 128)


CASES = [
    ((60, 80), (10, 10, 20, 25)),      # downscale: INTER_AREA
    ((60, 80), (0, 0, 30, 40)),        # top-left, negative pad
    ((60, 80), (25, 30, 20, 20)),      # bottom-right edge
    ((128, 128), (0, 0, 100, 100)),    # large crop, slight downscale
    ((120, 200), (150, 5, 40, 30)),    # wide frame, right edge
    ((40, 40), (0, 0, 39, 39)),        # whole tiny frame
    ((90, 120), (2, 2, 8, 8)),         # upscale: INTER_LANCZOS4
    ((300, 300), (250, 250, 45, 45)),  # bottom-right beyond frame
    ((64, 64), (60, 60, 3, 3)),        # very small box, heavy padding
]


@pytest.mark.parametrize("shape,box", CASES)
def test_tensor_is_bit_identical_to_upstream(shape, box):
    rng = np.random.default_rng(abs(hash((shape, box))) % (2**32))
    frame = rng.integers(0, 256, (*shape, 3), dtype=np.uint8)
    ours = to_tensor(crop_face(frame, list(box), _spec()), _spec())
    reference = _upstream(frame, box)[None, ...]
    assert ours.shape == reference.shape == (1, 3, 128, 128)
    assert ours.dtype == reference.dtype == np.float32
    # Exact equality, not "close": no multiply/divide or interpolation drift.
    assert np.array_equal(ours, reference)


def test_crop_size_matches_upstream_for_edge_boxes():
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    # A 40x20 box becomes a 60x60 square, padded with reflection at the edges.
    crop = crop_face(frame, [80, 0, 40, 20], _spec())
    assert crop.shape == (60, 60, 3)
    # Same geometry as upstream when fed (x1, y1, x2, y2).
    reference = upstream_crop(frame[:, :, ::-1], (80, 0, 120, 20), 1.5)
    assert np.array_equal(crop, reference[:, :, ::-1])


def test_manifest_preprocessing_is_the_upstream_pipeline():
    manifest = json.loads(ml_config.PAD_MANIFEST_PATH.read_text(encoding="utf-8"))
    spec = PreprocessSpec.from_manifest(manifest["preprocessing"], require_verified=True)
    assert spec.input_size == 128
    assert spec.layout == "NCHW"
    assert spec.color == "RGB"
    assert spec.scale == pytest.approx(1.0 / 255.0)
    assert spec.mean == (0.0, 0.0, 0.0)
    assert spec.std == (1.0, 1.0, 1.0)
    assert spec.resize_mode == "LETTERBOX"
    assert spec.interpolation == "AUTO"
    assert spec.border == "REFLECT101"
    assert spec.crop_expansion == pytest.approx(1.5)
    assert spec.crop_square is True


def test_rgb_channels_are_reversed_before_normalisation():
    crop = np.zeros((32, 32, 3), dtype=np.uint8)
    crop[:, :, 0] = 10   # B
    crop[:, :, 1] = 20   # G
    crop[:, :, 2] = 30   # R
    tensor = to_tensor(crop, _spec())
    assert tensor[0, 0, 0, 0] == pytest.approx(30 / 255)
    assert tensor[0, 2, 0, 0] == pytest.approx(10 / 255)
