"""Explicit ML failure types.

The pipeline never silently substitutes a weaker model.  When a genuine model is
missing or inference fails, callers receive one of these exceptions (or an
explicit ``*_UNAVAILABLE`` result when probing health) and must fail closed:
no biometric template and no attendance record may be created.
"""


class ModelUnavailableError(RuntimeError):
    """A required pretrained model is not installed or could not be loaded."""

    code = "model_unavailable"


class InferenceError(RuntimeError):
    """The model loaded but could not produce a valid result for this input."""

    code = "inference_error"


class QualityRejectedError(ValueError):
    """The image/crop is unsuitable for a reliable embedding."""

    code = "quality_rejected"
