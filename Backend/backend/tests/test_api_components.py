def test_five_components_with_valid_health(client):
    comps = client.get("/api/components").json()
    assert [c["id"] for c in comps] == ["motor", "bearings", "impeller", "seal", "casing"]
    assert all(0 <= c["health"] <= 1 and c["status"] in ("normal", "warning", "critical") for c in comps)


def test_only_the_faulty_component_degrades(client, helpers):
    helpers.inject(client, "cavitation", 85)
    by = {c["id"]: c for c in client.get("/api/components").json()}
    assert by["impeller"]["status"] == "critical"
    assert all(by[i]["status"] == "normal" for i in ("motor", "bearings", "seal", "casing"))


def test_graph_uses_from_key_and_valid_nodes(client):
    g = client.get("/api/graph").json()
    ids = {n["id"] for n in g["nodes"]}
    assert g["edges"] and all(e["from"] in ids and e["to"] in ids for e in g["edges"])
