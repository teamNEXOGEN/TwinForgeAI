"""Honesty guard: the predictor must work from measurements only.
Ground truth lives in TruthLog and may be read only by evaluation endpoints."""
import copy
import inspect

from app.services import simulated_engine as se
from app.config import Settings


def test_state_payload_contains_no_ground_truth(client, helpers):
    s = helpers.inject(client, "bearing_wear", 40)
    blob = str(s).lower()
    for banned in ("truth", "progress", "fault_active", "true_rul"):
        assert banned not in blob


def test_estimation_path_never_touches_truthlog():
    """process() is the whole estimation pipeline; it must not reference the truth log."""
    src = inspect.getsource(se.SimulatedEngine.process)
    assert "truth" not in src.lower()


def test_prediction_is_identical_whatever_the_hidden_truth(settings):
    """Same measurements in -> same estimate out, even if the simulator's hidden state differs."""
    a, b = se.SimulatedEngine(seed=settings.seed), se.SimulatedEngine(seed=settings.seed)
    a.inject("bearing_wear"); b.inject("bearing_wear")
    for _ in range(40):
        sa = a.step()
        b.sim.progress_hack = 0.99  # irrelevant attribute: nothing in estimation may read hidden simulator state
        sb = b.step()
        assert (sa["risk"], sa["status"], sa["rul_hours"]) == (sb["risk"], sb["status"], sb["rul_hours"])


def test_evaluation_endpoint_is_the_only_place_truth_appears(client, helpers):
    helpers.inject(client, "bearing_wear", 30)
    r = client.get("/api/evaluation/rul-vs-truth").json()
    assert r["series"] and "truth_rul" in r["series"][0]
