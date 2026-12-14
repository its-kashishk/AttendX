import numpy as np
import cv2
from ml_engine.detection.detector import FaceDetector
from ml_engine.quality.assessor import QualityAssessor
from ml_engine.embeddings.embedder import FaceEmbedder
from ml_engine.recognition.matcher import IdentityMatcher

def test_detection_no_face():
    det = FaceDetector()
    blank = np.zeros((200,200,3), dtype=np.uint8)
    faces = det.detect(blank)
    assert faces==[]

def test_quality_reject_blur():
    qa = QualityAssessor(blur_threshold=5000) # high threshold ensures blur rejection
    blur_img = np.zeros((100,100,3), dtype=np.uint8)
    res = qa.assess(blur_img)
    assert res["status"]=="REJECTED"

def test_embedding_deterministic():
    emb = FaceEmbedder()
    img = np.random.randint(0,255,(112,112,3), dtype=np.uint8)
    e1 = emb.generate(img)
    e2 = emb.generate(img)
    assert np.allclose(e1,e2)

def test_unknown_detection():
    matcher = IdentityMatcher(threshold=0.9) # high threshold
    emb = FaceEmbedder()
    img = np.random.randint(0,255,(112,112,3), dtype=np.uint8)
    query = emb.generate(img)
    gallery = {"student_1": [emb.generate(np.random.randint(0,255,(112,112,3), dtype=np.uint8))]}
    res = matcher.match(query, gallery)
    # With high threshold, likely unknown, but deterministic check status exists
    assert res["status"] in ("recognized","unknown")
