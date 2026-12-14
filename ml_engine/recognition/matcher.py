"""M5/M6 — Identity matching with unknown and near-tie rejection.

Gallery: ``{identity_key: [unit-length embedding, ...]}``.  Each identity is
scored by its best template (standard for multi-image enrollment).  A nearest
neighbour is only accepted when it clears the configured cosine threshold and is
not effectively tied with a second identity.
"""
from __future__ import annotations

import numpy as np

from ml_engine import config


class IdentityMatcher:
    def __init__(self, threshold: float | None = None, ambiguity_margin: float | None = None):
        self.threshold = float(config.DEFAULT_SFACE_THRESHOLD if threshold is None else threshold)
        self.ambiguity_margin = float(
            config.AMBIGUITY_MARGIN if ambiguity_margin is None else ambiguity_margin
        )

    def set_threshold(self, threshold: float) -> None:
        self.threshold = float(threshold)

    def match(self, query_emb: np.ndarray | None, gallery: dict, threshold: float | None = None) -> dict:
        thr = float(self.threshold if threshold is None else threshold)
        if query_emb is None:
            return {"status": "no_embedding", "identity_key": None, "match_score": 0.0,
                    "threshold": thr, "reason": "no embedding produced"}
        query = np.asarray(query_emb, dtype=np.float32).reshape(-1)
        if not np.isfinite(query).all():
            return {"status": "unknown", "identity_key": None, "match_score": 0.0,
                    "threshold": thr, "reason": "embedding is not finite"}
        qnorm = float(np.linalg.norm(query))
        if qnorm <= 1e-8:
            return {"status": "unknown", "identity_key": None, "match_score": 0.0,
                    "threshold": thr, "reason": "embedding has zero length"}
        query = query / qnorm

        scored: list[tuple[str, float]] = []
        skipped = 0
        for key, embeddings in (gallery or {}).items():
            best = None
            for emb in embeddings or []:
                vec = np.asarray(emb, dtype=np.float32).reshape(-1)
                if vec.size != query.size or not np.isfinite(vec).all():
                    skipped += 1
                    continue
                norm = float(np.linalg.norm(vec))
                if norm <= 1e-8:
                    skipped += 1
                    continue
                score = float(np.dot(query, vec / norm))
                best = score if best is None else max(best, score)
            if best is not None:
                scored.append((key, best))
        scored.sort(key=lambda item: item[1], reverse=True)

        if not scored:
            return {"status": "unknown", "identity_key": None, "match_score": 0.0,
                    "threshold": thr, "skipped_templates": skipped,
                    "reason": "no comparable templates in the gallery"}

        best_key, best_score = scored[0]
        runner_up = scored[1][1] if len(scored) > 1 else None
        candidates = [{"identity_key": key, "score": round(score, 4)} for key, score in scored[:3]]

        result = {
            "identity_key": None,
            "match_score": round(best_score, 6),
            "best_candidate": best_key,
            "threshold": thr,
            "ambiguity_margin": self.ambiguity_margin,
            "candidates": candidates,
            "skipped_templates": skipped,
        }
        if best_score < thr:
            return {**result, "status": "unknown",
                    "reason": f"best score {best_score:.3f} is below threshold {thr:.3f}"}
        if runner_up is not None and (best_score - runner_up) < self.ambiguity_margin:
            return {**result, "status": "ambiguous", "runner_up_score": round(runner_up, 6),
                    "reason": (f"top two identities differ by {best_score - runner_up:.3f}, "
                               f"less than the {self.ambiguity_margin:.3f} margin")}
        return {**result, "status": "recognized", "identity_key": best_key,
                "reason": None}
