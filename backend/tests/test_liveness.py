import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from app.services.liveness import evaluate_head_turn, combine_challenges


def test_left_turn_motion_is_observed_but_not_live():
    result = evaluate_head_turn([.60, .58, .55, .51, .49], "LEFT")
    assert result.status == "CHALLENGE_RESPONSE_OBSERVED"
    assert "NOT established" in result.reason


def test_insufficient_frames_are_inconclusive():
    assert evaluate_head_turn([.5, .4], "LEFT").status == "INCONCLUSIVE"


def test_wrong_direction_is_inconclusive():
    assert evaluate_head_turn([.4, .45, .5, .55, .6], "LEFT").status == "INCONCLUSIVE"


def test_two_challenges_do_not_claim_verified_liveness():
    a = evaluate_head_turn([.6, .58, .55, .51, .49], "LEFT")
    b = evaluate_head_turn([.4, .42, .45, .49, .51], "RIGHT")
    result = combine_challenges([a, b])
    assert result.status == "CHALLENGE_RESPONSE_OBSERVED"
    assert "not interpret as verified liveness" in result.reason
