"""Mock ML provider for backend unit tests only. Returns valid contract objects."""
import datetime
def mock_recognized(identity_key="student_001", score=0.88):
    return {
        "identity_key": identity_key,
        "status": "recognized",
        "match_score": score,
        "quality_status": "ACCEPTED",
        "quality_reason": None,
        "liveness_status": "LIVE",
        "timestamp": datetime.datetime.utcnow().isoformat()+"Z",
        "model_version": "mock-1",
        "bbox": [10,10,80,80]
    }
def mock_unknown(score=0.2):
    return {
        "identity_key": None,
        "status": "unknown",
        "match_score": score,
        "quality_status": "ACCEPTED",
        "quality_reason": None,
        "liveness_status": "LIVE",
        "timestamp": datetime.datetime.utcnow().isoformat()+"Z",
        "model_version": "mock-1",
        "bbox": [10,10,80,80]
    }
