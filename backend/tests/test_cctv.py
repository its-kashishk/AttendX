from conftest import make_session

OUTCOMES = ["PRESENT_OBSERVED", "NOT_OBSERVED", "INCONCLUSIVE", "CAMERA_UNAVAILABLE"]


def _setup(client, world):
    h = world["h"]["f1"]
    sid = make_session(client, h, world["course"].id, world["A"].id, attendance_mode="cctv")
    client.post(f"/api/sessions/{sid}/start", headers=h)
    cps = client.post(f"/api/cctv/sessions/{sid}/checkpoints/schedule", headers=h).json()
    return h, sid, cps


def _obs(client, h, sid, cp, student, outcome):
    return client.post(f"/api/cctv/sessions/{sid}/checkpoints/{cp['id']}/observe",
                       json={"student_id": student, "outcome": outcome}, headers=h)


def test_four_configured_checkpoints_with_windows(client, world):
    h, sid, cps = _setup(client, world)
    assert [c["checkpoint_index"] for c in cps] == [0, 1, 2, 3]
    assert all(c["window_start"] and c["window_end"] for c in cps)
    again = client.post(f"/api/cctv/sessions/{sid}/checkpoints/schedule", headers=h).json()
    assert [c["id"] for c in again] == [c["id"] for c in cps]          # idempotent


def test_outcomes_validated_and_deduplicated(client, world):
    h, sid, cps = _setup(client, world)
    A1, A2, A3 = (world["students"][k].id for k in ("A1", "A2", "A3"))
    assert _obs(client, h, sid, cps[0], A1, "BANANA").status_code == 422
    for i, o in enumerate(OUTCOMES[:3]):
        assert _obs(client, h, sid, cps[i], A2, o).status_code == 201
    assert _obs(client, h, sid, cps[3], A3, "CAMERA_UNAVAILABLE").status_code == 201
    assert _obs(client, h, sid, cps[0], A2, "PRESENT_OBSERVED").status_code == 409


def test_checkpoint_session_mismatch_and_non_member_rejected(client, world):
    h, sid, cps = _setup(client, world)
    other = make_session(client, h, world["course"].id, world["A"].id)
    assert _obs(client, h, other, cps[0], world["students"]["A1"].id, "PRESENT_OBSERVED").status_code == 404
    assert _obs(client, h, sid, cps[0], world["students"]["B1"].id, "PRESENT_OBSERVED").status_code == 422


def test_policy_and_restriction_to_enrolled_students(client, world):
    h, sid, cps = _setup(client, world)
    A1, A2, A3 = (world["students"][k].id for k in ("A1", "A2", "A3"))
    for cp, o in zip(cps, ["PRESENT_OBSERVED", "PRESENT_OBSERVED", "NOT_OBSERVED", "NOT_OBSERVED"]):
        _obs(client, h, sid, cp, A1, o)                       # 2/4 valid -> PRESENT
    for cp, o in zip(cps, ["PRESENT_OBSERVED", "NOT_OBSERVED", "NOT_OBSERVED", "NOT_OBSERVED"]):
        _obs(client, h, sid, cp, A2, o)                       # 1/4 -> REVIEW_REQUIRED
    for cp, o in zip(cps, ["PRESENT_OBSERVED", "PRESENT_OBSERVED", "PRESENT_OBSERVED", "INCONCLUSIVE"]):
        _obs(client, h, sid, cp, A3, o)                       # 3 valid only -> PARTIAL_EVIDENCE
    res = client.post(f"/api/cctv/sessions/{sid}/aggregate", headers=h).json()
    by = {s["student_id"]: s for s in res["suggestions"]}
    assert set(by) == {A1, A2, A3}                             # section B students never included
    assert by[A1]["suggested_outcome"] == "PRESENT" and by[A1]["positive_checkpoints"] == 2
    assert by[A2]["suggested_outcome"] == "REVIEW_REQUIRED"
    assert by[A3]["suggested_outcome"] == "PARTIAL_EVIDENCE" and by[A3]["inconclusive_checkpoints"] == 1
    assert all(s["review_status"] == "PENDING_REVIEW" for s in by.values())
    # aggregation never creates final attendance
    assert client.get(f"/api/attendance/?session_id={sid}", headers=h).json() == []


def test_camera_unavailable_checkpoint_is_not_absence(client, world):
    h, sid, cps = _setup(client, world)
    A1 = world["students"]["A1"].id
    assert client.post(f"/api/cctv/sessions/{sid}/checkpoints/{cps[3]['id']}/status",
                       json={"status": "camera_unavailable"}, headers=h).status_code == 422   # reason required
    client.post(f"/api/cctv/sessions/{sid}/checkpoints/{cps[3]['id']}/status",
                json={"status": "camera_unavailable", "reason": "stream dropped"}, headers=h)
    for cp in cps[:3]:
        _obs(client, h, sid, cp, A1, "NOT_OBSERVED")
    s = next(x for x in client.post(f"/api/cctv/sessions/{sid}/aggregate", headers=h).json()["suggestions"]
             if x["student_id"] == A1)
    assert s["suggested_outcome"] == "PARTIAL_EVIDENCE" and s["camera_unavailable_checkpoints"] == 1


def test_approval_is_only_path_to_final_record_and_is_frozen(client, world):
    h, sid, cps = _setup(client, world)
    A1, A2 = world["students"]["A1"].id, world["students"]["A2"].id
    for cp in cps[:2]:
        _obs(client, h, sid, cp, A1, "PRESENT_OBSERVED")
    for cp in cps[2:]:
        _obs(client, h, sid, cp, A1, "NOT_OBSERVED")
    sugs = {s["student_id"]: s for s in client.post(f"/api/cctv/sessions/{sid}/aggregate", headers=h).json()["suggestions"]}
    client.post(f"/api/sessions/{sid}/end", headers=h)               # reviewed after class
    r = client.post(f"/api/cctv/suggestions/{sugs[A1]['id']}/review", json={"action": "approve"}, headers=h)
    assert r.status_code == 200 and r.json()["review_status"] == "APPROVED" and r.json()["reviewer_name"] == "F1"
    recs = client.get(f"/api/attendance/?session_id={sid}", headers=h).json()
    assert [(x["student_id"], x["status"], x["source"]) for x in recs] == [(A1, "present", "cctv")]
    # re-aggregation after new evidence must not touch the approved suggestion
    before = client.get(f"/api/cctv/sessions/{sid}/suggestions", headers=h).json()
    res = client.post(f"/api/cctv/sessions/{sid}/aggregate", headers=h).json()
    assert res["summary"]["unchanged_reviewed"] == 1
    after = {s["id"]: s for s in res["suggestions"]}
    approved_before = next(s for s in before if s["student_id"] == A1)
    assert after[approved_before["id"]] == approved_before
    # cannot review twice
    assert client.post(f"/api/cctv/suggestions/{sugs[A1]['id']}/review", json={"action": "reject", "reason": "oops wrong"},
                       headers=h).status_code == 409
    # REVIEW_REQUIRED cannot be approved without an explicit decision and reason
    assert client.post(f"/api/cctv/suggestions/{sugs[A2]['id']}/review", json={"action": "approve"}, headers=h).status_code == 422
    r = client.post(f"/api/cctv/suggestions/{sugs[A2]['id']}/review",
                    json={"action": "approve", "final_status": "absent", "reason": "confirmed with class"}, headers=h)
    assert r.status_code == 200 and r.json()["final_status"] == "absent"


def test_reject_and_manual_review_need_reasons_and_write_nothing(client, world):
    h, sid, cps = _setup(client, world)
    sugs = client.post(f"/api/cctv/sessions/{sid}/aggregate", headers=h).json()["suggestions"]
    a, b = sugs[0]["id"], sugs[1]["id"]
    assert client.post(f"/api/cctv/suggestions/{a}/review", json={"action": "reject"}, headers=h).status_code == 422
    assert client.post(f"/api/cctv/suggestions/{b}/review", json={"action": "needs_manual_check"}, headers=h).status_code == 422
    r1 = client.post(f"/api/cctv/suggestions/{a}/review", json={"action": "reject", "reason": "camera angle poor"}, headers=h)
    r2 = client.post(f"/api/cctv/suggestions/{b}/review", json={"action": "needs_manual_check", "reason": "check roll"}, headers=h)
    assert r1.json()["review_status"] == "REJECTED" and r2.json()["review_status"] == "NEEDS_MANUAL_CHECK"
    assert client.get(f"/api/attendance/?session_id={sid}", headers=h).json() == []
    actions = {x["action"] for x in client.get("/api/audit/?action=cctv.suggestion", headers=world["h"]["admin"]).json()}
    assert {"cctv.suggestion_reject", "cctv.suggestion_needs_manual_check"} <= actions
    # NEEDS_MANUAL_CHECK can later be decided
    assert client.post(f"/api/cctv/suggestions/{b}/review",
                       json={"action": "approve", "final_status": "present", "reason": "verified by roll call"},
                       headers=h).status_code == 200


def test_no_simulate_endpoint(client, world):
    h, sid, _ = _setup(client, world)
    assert client.post(f"/api/cctv/sessions/{sid}/simulate", headers=h).status_code in (404, 405)
