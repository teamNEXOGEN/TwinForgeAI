import pytest


@pytest.mark.parametrize("scn,quality", [("sensor_stuck", "stuck"), ("sensor_dropout", "dropout"), ("sensor_drift", "drift")])
def test_sensor_faults_are_named_and_do_not_become_pump_alarms(client, helpers, scn, quality):
    s = helpers.inject(client, scn, 60)
    assert quality in s["quality"].values()
    assert s["diagnosis"]["sensor_fault"] is True
    assert s["status"] != "critical"
    assert all(c["status"] == "normal" for c in s["components"])


def test_drift_that_is_corroborated_is_treated_as_a_real_fault(client, helpers):
    """Seal leakage first looks like a lone drifting sensor; it must NOT be written off as a sensor fault."""
    s = helpers.inject(client, "seal_leakage", 70)
    assert s["diagnosis"]["failure_mode"] == "seal_leakage" and not s["diagnosis"].get("sensor_fault")


def test_recovery_after_a_sensor_fault(client, helpers):
    helpers.inject(client, "sensor_stuck", 20)
    s = helpers.inject(client, "normal_operation", 30)
    assert s["diagnosis"] is None and all(v == "ok" for v in s["quality"].values())
