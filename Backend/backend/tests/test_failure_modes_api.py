def test_four_failure_modes_with_signatures(client):
    fm = client.get("/api/failure-modes").json()
    assert set(fm) == {"bearing_wear", "cavitation", "overheating", "seal_leakage"}
    assert all(v["label"] and v["component"] and v["signature"] for v in fm.values())


def test_modes_point_at_real_components(client):
    comps = {c["id"] for c in client.get("/api/components").json()}
    assert {v["component"] for v in client.get("/api/failure-modes").json().values()} <= comps


def test_diagnosis_matches_the_injected_mode(client, helpers):
    for mode in ("bearing_wear", "cavitation", "overheating", "seal_leakage"):
        s = helpers.inject(client, mode, 70)
        assert s["diagnosis"]["failure_mode"] == mode, mode
