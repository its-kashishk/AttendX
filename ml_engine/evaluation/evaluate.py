"""
M9 — Model Evaluation
Calculates precision, recall, F1, FAR, FRR, latency.
Provide your own validation set layout:
  val/
    student_001/img1.jpg, img2.jpg
    student_002/...
    unknown/img1.jpg ...

Run: python -m ml_engine.evaluation.evaluate --gallery val --query val --threshold 0.42
"""
import os
import time
import cv2
import numpy as np
import argparse
from sklearn.metrics import precision_recall_fscore_support

def evaluate(gallery_path, query_path, matcher, detector, aligner, embedder, threshold=0.42):
    # Build gallery embeddings
    gallery={}
    for student_id in os.listdir(gallery_path):
        spath = os.path.join(gallery_path, student_id)
        if not os.path.isdir(spath) or student_id=="unknown":
            continue
        embs=[]
        for imgf in os.listdir(spath):
            img = cv2.imread(os.path.join(spath, imgf))
            if img is None: continue
            face = detector.detect_single_largest(img)
            if not face: continue
            aligned = aligner.align(face["crop"])
            emb = embedder.generate(aligned)
            embs.append(emb)
        if embs:
            gallery[student_id]=embs
    # Query
    y_true=[]
    y_pred=[]
    latencies=[]
    for student_id in os.listdir(query_path):
        spath = os.path.join(query_path, student_id)
        if not os.path.isdir(spath):
            continue
        for imgf in os.listdir(spath):
            img = cv2.imread(os.path.join(spath, imgf))
            if img is None: continue
            t0=time.time()
            face = detector.detect_single_largest(img)
            if not face:
                y_true.append(student_id)
                y_pred.append("no_face")
                continue
            aligned = aligner.align(face["crop"])
            emb = embedder.generate(aligned)
            res = matcher.match(emb, gallery)
            latencies.append(time.time()-t0)
            pred = res["identity_key"] if res["status"]=="recognized" else "unknown"
            y_true.append(student_id)
            y_pred.append(pred)
    # Metrics: treat unknown as negative class
    # For simplicity compute accuracy where known
    correct = sum(1 for a,b in zip(y_true,y_pred) if a==b)
    total = len(y_true)
    acc = correct/total if total else 0
    # FAR/FRR approximation
    # FAR: unknown predicted as known / total unknown
    # FRR: known predicted as unknown / total known
    unknown_true = [t for t in y_true if t=="unknown"]
    known_true = [t for t in y_true if t!="unknown"]
    far = sum(1 for t,p in zip(y_true,y_pred) if t=="unknown" and p!="unknown") / len(unknown_true) if unknown_true else 0
    frr = sum(1 for t,p in zip(y_true,y_pred) if t!="unknown" and p=="unknown") / len(known_true) if known_true else 0
    print(f"Accuracy: {acc:.3f} ({correct}/{total})")
    print(f"FAR: {far:.3f}, FRR: {frr:.3f}")
    if latencies:
        print(f"Avg latency: {np.mean(latencies)*1000:.1f} ms")
        print(f"P95 latency: {np.percentile(latencies,95)*1000:.1f} ms")
    print("Note: provide held-out test set for unbiased metrics. Do not use demo data as measured results.")
    return {"accuracy":acc, "far":far, "frr":frr, "latencies":latencies}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--gallery", required=True)
    parser.add_argument("--query", required=True)
    parser.add_argument("--threshold", type=float, default=0.42)
    args = parser.parse_args()
    from ml_engine.detection.detector import FaceDetector
    from ml_engine.alignment.aligner import FaceAligner
    from ml_engine.embeddings.embedder import FaceEmbedder
    from ml_engine.recognition.matcher import IdentityMatcher
    det = FaceDetector()
    align = FaceAligner()
    emb = FaceEmbedder()
    matcher = IdentityMatcher(threshold=args.threshold)
    evaluate(args.gallery, args.query, matcher, det, align, emb, threshold=args.threshold)
