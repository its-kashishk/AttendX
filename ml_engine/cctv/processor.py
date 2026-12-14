"""
CCTV Checkpoint workflow for recorded video demo mode
Samples frames over window, runs recognition pipeline per checkpoint
"""
import cv2
import os
from datetime import datetime, timedelta

class CCTVProcessor:
    def __init__(self, detector, aligner, quality, embedder, matcher, liveness):
        self.detector = detector
        self.aligner = aligner
        self.quality = quality
        self.embedder = embedder
        self.matcher = matcher
        self.liveness = liveness

    def process_video(self, video_path, checkpoints, gallery, sample_fps=1):
        """
        checkpoints: list of {id, scheduled_at, window_seconds, index}
        gallery: {identity_key: [embeddings]}
        Returns observations per checkpoint
        """
        if not os.path.exists(video_path):
            return {"error": f"video not found: {video_path}"}
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return {"error": "cannot open video"}
        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        observations=[]
        # For simplicity, sample uniformly
        for cp in checkpoints:
            # Seek to simulated time: checkpoint index * 10min ~ map to video time proportionally
            # In demo, just sample evenly across video
            cp_frames = []
            start_frame = int((cp["index"] / 4) * total_frames)
            end_frame = min(start_frame + int(cp["window_seconds"]*fps), total_frames)
            step = max(1, int(fps / sample_fps))
            for fno in range(start_frame, end_frame, step):
                cap.set(cv2.CAP_PROP_POS_FRAMES, fno)
                ret, frame = cap.read()
                if not ret:
                    continue
                faces = self.detector.detect(frame)
                for face in faces:
                    q = self.quality.assess(face["crop"])
                    if q["status"]=="REJECTED":
                        continue
                    aligned = self.aligner.align(face["crop"])
                    emb = self.embedder.generate(aligned)
                    match = self.matcher.match(emb, gallery)
                    # record observation per face
                    outcome = "PRESENT_OBSERVED" if match["status"]=="recognized" else "NOT_OBSERVED"
                    observations.append({
                        "checkpoint_id": cp["id"],
                        "checkpoint_index": cp["index"],
                        "identity_key": match.get("identity_key"),
                        "match_score": match.get("match_score"),
                        "outcome": outcome,
                        "frame_no": fno
                    })
            # deduce per-student deduplication: one observation per student per checkpoint (max score)
            # handled by caller aggregation
        cap.release()
        return {"observations": observations, "total_frames": total_frames}
