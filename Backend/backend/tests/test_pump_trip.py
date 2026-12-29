"""Bearing wear must behave like the real machine: damage spreads to the impeller and motor,
health falls all the way to 0, and the protection relay trips so the pump STOPS."""
import pytest

from app.config import Settings
from app.services.simulated_engine import SimulatedEngine


def run_wear(engine, ticks=100):
    engine.inject("bearing_wear")
    return [engine.step() for _ in range(ticks)]


def first_trip(states):
    return next(i for i, s in enumerate(states) if s["pump_state"] == "tripped")


def test_pump_trips_and_everything_stops():
    states = run_wear(SimulatedEngine(seed=42))
    i = first_trip(states)
    tripped = states[i]
    assert tripped["status"] == "critical" and tripped["health_score"] == 0.0 and tripped["risk"] == 1.0
    tel = tripped["telemetry"]
    assert tel["speed_rpm"] == tel["motor_current_a"] == tel["flow_m3h"] == tel["vibration_mm_s"] == 0
    assert tel["discharge_pressure_bar"] == tel["suction_pressure_bar"]  # no head: delta-P is 0, never negative
    assert tripped["trip"]["component"] == "bearings" and "trip" in tripped["trip"]["reason"].lower()
    assert tripped["rul_hours"] == {"p10": 0.0, "p50": 0.0, "p90": 0.0}


def test_failure_chain_bearings_then_impeller_and_motor_reach_zero():
    states = run_wear(SimulatedEngine(seed=42))
    tripped = states[first_trip(states)]
    health = {c["id"]: c["health"] for c in tripped["components"]}
    assert health["bearings"] == health["impeller"] == health["motor"] == 0.0
    assert health["casing"] > 0  # unrelated parts keep their last health


def test_motor_is_healthy_early_and_degrades_as_a_consequence():
    states = run_wear(SimulatedEngine(seed=42))
    motor = [next(c["health"] for c in s["components"] if c["id"] == "motor") for s in states[: first_trip(states)]]
    assert motor[5] > 0.85                    # early on the motor is fine
    assert motor[-1] < 0.5 and motor[-1] < motor[5]   # by the end the overload has hurt it


def test_health_actually_reaches_zero_not_a_floor():
    states = run_wear(SimulatedEngine(seed=42))
    assert min(s["health_score"] for s in states) == 0.0


def test_stays_stopped_until_reset_or_new_scenario():
    e = SimulatedEngine(seed=42)
    states = run_wear(e, 120)
    assert all(s["pump_state"] == "tripped" for s in states[first_trip(states):])
    e.reset()
    assert e.current()["pump_state"] == "running" and e.current()["telemetry"]["speed_rpm"] > 0
    e.inject("bearing_wear"); [e.step() for _ in range(100)]
    assert e.current()["pump_state"] == "tripped"
    e.inject("normal_operation")
    assert e.step()["pump_state"] == "running"


def test_bearing_temperature_cools_down_after_trip():
    states = run_wear(SimulatedEngine(seed=42), 110)
    i = first_trip(states)
    temps = [s["telemetry"]["bearing_temp_c"] for s in states[i:]]
    assert temps[-1] < temps[0]


def test_diagnosis_still_names_the_root_cause_after_trip():
    states = run_wear(SimulatedEngine(seed=42))
    d = states[first_trip(states)]["diagnosis"]
    assert d["failure_mode"] == "bearing_wear" and d["component"] == "bearings"
    assert any("Protection relay" in line for line in d["evidence"])


@pytest.mark.parametrize("scenario", ["sensor_stuck", "sensor_dropout", "sensor_drift", "high_load_normal", "normal_operation"])
def test_non_failures_never_trip(scenario):
    e = SimulatedEngine(seed=42); e.inject(scenario)
    assert all(e.step()["pump_state"] == "running" for _ in range(100))


# scenario -> (root component, components that must be dead after the trip, word expected in the advice)
FAULT_ENDINGS = {
    "bearing_wear": ("bearings", {"bearings", "impeller", "motor"}, "bearings"),
    "overheating": ("motor", {"motor"}, "winding"),
    "cavitation": ("impeller", {"impeller"}, "impeller"),
    "seal_leakage": ("seal", {"seal"}, "seal"),
}


@pytest.mark.parametrize("scenario", list(FAULT_ENDINGS))
def test_every_fault_ends_with_the_pump_stopped(scenario):
    root, dead, word = FAULT_ENDINGS[scenario]
    e = SimulatedEngine(seed=42)
    e.inject(scenario)
    states = [e.step() for _ in range(100)]
    t = states[first_trip(states)]
    health = {c["id"]: c["health"] for c in t["components"]}
    assert all(health[c] == 0.0 for c in dead)
    assert t["telemetry"]["speed_rpm"] == t["telemetry"]["motor_current_a"] == t["telemetry"]["flow_m3h"] == 0
    assert t["diagnosis"]["failure_mode"] == scenario and t["diagnosis"]["component"] == root
    assert word in e.recommendation()["action"].lower()


@pytest.mark.parametrize("scenario", [k for k in FAULT_ENDINGS if k != "seal_leakage"])
def test_a_dead_root_component_never_keeps_running(scenario):
    """The reported bug: motor health hit 0 but the motor was still turning."""
    root = FAULT_ENDINGS[scenario][0]
    e = SimulatedEngine(seed=42); e.inject(scenario)
    for _ in range(100):
        s = e.step()
        h = next(c["health"] for c in s["components"] if c["id"] == root)
        if h <= 0.02:
            assert s["pump_state"] == "tripped" and s["telemetry"]["speed_rpm"] == 0


def test_overheating_motor_stops_when_it_dies():
    e = SimulatedEngine(seed=42); e.inject("overheating")
    states = [e.step() for _ in range(100)]
    t = states[first_trip(states)]
    assert "thermal" in t["trip"]["reason"].lower()
    assert next(c["health"] for c in t["components"] if c["id"] == "bearings") > 0   # the rest of the pump survives
    assert next(c["health"] for c in t["components"] if c["id"] == "impeller") > 0.5


# ---- through the API ---------------------------------------------------------------------
def test_api_shows_trip_event_recommendation_and_reset(client, helpers):
    helpers.inject(client, "bearing_wear", 100)
    s = client.get("/api/state").json()
    assert s["pump_state"] == "tripped" and s["trip"]["reason"]
    events = [e["message"] for e in client.get("/api/events?limit=100").json()]
    assert sum("Protection trip" in m for m in events) == 1       # logged once, not every tick
    rec = client.get("/api/recommendation").json()
    assert rec["urgency"] == "critical" and "tripped" in rec["action"].lower() and "restart" in rec["action"].lower()
    client.post("/api/replay/reset", json={})
    assert client.get("/api/state").json()["pump_state"] == "running"


def test_running_state_has_the_trip_fields_too(client):
    s = client.get("/api/state").json()
    assert s["pump_state"] == "running" and s["trip"] is None


def test_adapter_engine_also_trips_for_every_fault():
    """Same behaviour with the real AiMl engine (engine: twinforge)."""
    from app.services.twinforge_adapter import TwinForgeAdapter
    a = TwinForgeAdapter(seed=42)
    for scenario, (root, dead, _word) in FAULT_ENDINGS.items():
        a.inject(scenario)
        states = [a.step() for _ in range(100)]
        t = states[first_trip(states)]
        health = {c["id"]: c["health"] for c in t["components"]}
        assert t["health_score"] == 0.0 and t["telemetry"]["speed_rpm"] == 0, scenario
        assert all(health[c] == 0.0 for c in dead), scenario
        for s in states:   # a dead root part never keeps running (seal leakage runs on until total failure)
            if scenario != "seal_leakage" and next(c["health"] for c in s["components"] if c["id"] == root) <= 0.02:
                assert s["pump_state"] == "tripped", scenario
    a.reset()
    assert a.current()["pump_state"] == "running"


# ---- seal leakage: keeps running while the leak grows, shuts down only at total failure ----------------
def test_seal_leak_keeps_running_with_a_critical_alert_then_shuts_down():
    e = SimulatedEngine(seed=42); e.inject("seal_leakage")
    states = [e.step() for _ in range(100)]
    i = first_trip(states)
    before = states[:i]
    assert i > 60
    crit_running = [s for s in before if s["status"] == "critical"]
    assert len(crit_running) >= 3                                   # critical alert while still running
    assert all(s["telemetry"]["speed_rpm"] > 0 and s["pump_state"] == "running" for s in crit_running)
    t = states[i]
    assert t["trip"]["kind"] == "shutdown" and "shutdown" in t["trip"]["reason"].lower()
    assert "TRIPPED" not in t["alerts"][0]["message"] and "SHUT DOWN" in t["alerts"][0]["message"]
    assert t["telemetry"]["speed_rpm"] == 0
    rec = e.recommendation()
    assert "tripped" not in rec["action"].lower() and "seal" in rec["action"].lower()


def test_other_faults_are_protection_trips():
    for sc in ("bearing_wear", "overheating", "cavitation"):
        e = SimulatedEngine(seed=42); e.inject(sc)
        states = [e.step() for _ in range(100)]
        assert states[first_trip(states)]["trip"]["kind"] == "trip"


def test_api_seal_shutdown_event_is_not_called_a_protection_trip(client, helpers):
    helpers.inject(client, "seal_leakage", 100)
    s = client.get("/api/state").json()
    assert s["pump_state"] == "tripped" and s["trip"]["kind"] == "shutdown"
    events = [e["message"] for e in client.get("/api/events?limit=100").json()]
    assert sum("Leak shutdown" in m for m in events) == 1
    assert not any("Protection trip" in m for m in events)


# ---- the five extended faults (AiMl engine only) ---------------------------------------------------------
# scenario -> (trip kind, root component, parts that must be dead, word expected in the advice)
EXTENDED_ENDINGS = {
    "suction_blockage": ("trip", "impeller", {"impeller"}, "strainer"),
    "shaft_misalignment": ("trip", "bearings", {"bearings"}, "align"),
    "coupling_looseness": ("trip", "bearings", {"bearings"}, "coupling"),
    "volute_erosion": ("shutdown", "casing", {"casing"}, "volute"),
    "wear_ring_clearance": ("shutdown", "casing", {"casing"}, "wear rings"),
}


@pytest.mark.parametrize("scenario", list(EXTENDED_ENDINGS))
def test_extended_faults_end_with_the_pump_stopped(scenario):
    from app.services.twinforge_adapter import TwinForgeAdapter
    kind, root, dead, word = EXTENDED_ENDINGS[scenario]
    a = TwinForgeAdapter(seed=42); a.inject(scenario)
    states = [a.step() for _ in range(110)]
    i = first_trip(states)
    t = states[i]
    assert t["trip"]["kind"] == kind
    assert t["health_score"] == 0.0 and t["telemetry"]["speed_rpm"] == t["telemetry"]["motor_current_a"] == t["telemetry"]["flow_m3h"] == 0
    assert {c["id"] for c in t["components"] if c["health"] == 0.0} >= dead
    assert t["diagnosis"]["failure_mode"] == scenario and t["diagnosis"]["component"] == root
    assert word in a.recommendation()["action"].lower()
    assert all(s["pump_state"] == "tripped" for s in states[i:])      # stays stopped
    # it ran, with a critical alert, before it stopped (the operator gets a warning period)
    assert any(s["status"] == "critical" and s["pump_state"] == "running" and s["telemetry"]["speed_rpm"] > 0 for s in states[:i])


@pytest.mark.parametrize("scenario", [k for k, v in EXTENDED_ENDINGS.items() if v[0] == "trip"])
def test_extended_protection_trips_use_trip_wording(scenario):
    from app.services.twinforge_adapter import TwinForgeAdapter
    a = TwinForgeAdapter(seed=42); a.inject(scenario)
    states = [a.step() for _ in range(110)]
    t = states[first_trip(states)]
    assert "PUMP TRIPPED" in t["alerts"][0]["message"]


@pytest.mark.parametrize("scenario", [k for k, v in EXTENDED_ENDINGS.items() if v[0] == "shutdown"])
def test_extended_shutdowns_run_on_critical_and_use_shutdown_wording(scenario):
    from app.services.twinforge_adapter import TwinForgeAdapter
    a = TwinForgeAdapter(seed=42); a.inject(scenario)
    states = [a.step() for _ in range(110)]
    i = first_trip(states)
    assert sum(1 for s in states[:i] if s["status"] == "critical") >= 10       # a long critical run-on
    t = states[i]
    assert "SHUT DOWN" in t["alerts"][0]["message"] and "TRIPPED" not in t["alerts"][0]["message"]
    assert "tripped" not in a.recommendation()["action"].lower()


def test_sensor_faults_and_normal_runs_never_stop_the_aiml_pump():
    from app.services.twinforge_adapter import TwinForgeAdapter
    for sc in ("normal_operation", "high_load_normal", "sensor_stuck", "sensor_dropout", "sensor_drift"):
        a = TwinForgeAdapter(seed=42); a.inject(sc)
        for _ in range(80):
            s = a.step()
            assert s["pump_state"] == "running" and s["telemetry"]["speed_rpm"] > 0, sc
            if sc.startswith("sensor_"):
                assert s["status"] != "critical", sc          # a bad instrument is a warning, not a failed pump
