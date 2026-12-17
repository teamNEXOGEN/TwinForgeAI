def test_create_list_update(client):
    r = client.post("/api/maintenance", json={"component": "bearings", "action": "Replace bearings", "priority": "high", "due_in_hours": 48})
    assert r.status_code == 201
    wo = r.json()
    assert wo["status"] == "open" and wo["id"] >= 1
    assert any(o["id"] == wo["id"] for o in client.get("/api/maintenance").json())
    u = client.patch(f"/api/maintenance/{wo['id']}", json={"status": "done", "note": "replaced"}).json()
    assert u["status"] == "done" and u["note"] == "replaced"
    assert client.get("/api/maintenance?status=open").json() == []


def test_validation_and_404(client):
    assert client.post("/api/maintenance", json={"action": "x"}).status_code == 422
    assert client.post("/api/maintenance", json={"action": "Fix it", "priority": "whenever"}).status_code == 422
    assert client.patch("/api/maintenance/999", json={"status": "done"}).status_code == 404
    assert client.patch("/api/maintenance/1", json={"status": "bogus"}).status_code == 422


def test_from_recommendation_needs_something_to_recommend(client, helpers):
    assert client.post("/api/maintenance/from-recommendation").status_code == 404
    helpers.inject(client, "bearing_wear", 85)
    r = client.post("/api/maintenance/from-recommendation")
    assert r.status_code == 201 and r.json()["priority"] == "urgent" and r.json()["component"] == "bearings"
