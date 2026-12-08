from fastapi.testclient import TestClient


def test_save_list_replace_and_delete(client: TestClient) -> None:
    saved = client.put(
        "/api/v1/saved-searches",
        json={"page": "jobs", "name": "Nairobi Java", "params": {"q": "java", "region": "kenya"}},
    )
    assert saved.status_code == 200
    first_id = saved.json()["id"]

    again = client.put(
        "/api/v1/saved-searches",
        json={"page": "jobs", "name": "Nairobi Java", "params": {"q": "spring"}},
    )
    assert again.json()["id"] == first_id  # same name: replaced, not duplicated
    assert again.json()["params"] == {"q": "spring"}

    client.put("/api/v1/saved-searches", json={"page": "hunt", "name": "Fintech", "params": {}})
    assert len(client.get("/api/v1/saved-searches").json()["items"]) == 2
    only_jobs = client.get("/api/v1/saved-searches", params={"page": "jobs"}).json()["items"]
    assert [s["name"] for s in only_jobs] == ["Nairobi Java"]

    assert client.delete(f"/api/v1/saved-searches/{first_id}").status_code == 204
    assert client.delete(f"/api/v1/saved-searches/{first_id}").status_code == 404
