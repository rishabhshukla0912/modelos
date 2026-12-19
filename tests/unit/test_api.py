"""API and routing tests. No native CLIs required."""

from fastapi.testclient import TestClient

from apps.api.main import app
from engine.routing import pick_provider


def test_health():
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_project_roundtrip():
    client = TestClient(app)
    created = client.post("/projects", json={"name": "Local", "instructions": "Stay in the worktree."})
    assert created.status_code == 200
    project_id = created.json()["id"]
    listed = client.get("/projects")
    assert any(item["id"] == project_id for item in listed.json()["projects"])
    patched = client.patch(f"/projects/{project_id}", json={"name": "Renamed"})
    assert patched.json()["name"] == "Renamed"


def test_repo_rejects_non_git(tmp_path):
    client = TestClient(app)
    response = client.post("/repos", json={"path": str(tmp_path)})
    assert response.status_code == 400


def test_repo_accepts_git(tmp_path):
    import subprocess

    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    client = TestClient(app)
    response = client.post("/repos", json={"path": str(tmp_path), "name": "demo"})
    assert response.status_code == 200
    assert response.json()["name"] == "demo"


def test_recover_missing():
    client = TestClient(app)
    response = client.post("/workflows/does-not-exist/recover")
    assert response.status_code == 404


def test_usage_has_no_invented_limits():
    client = TestClient(app)
    payload = client.get("/usage").json()
    assert payload["limits"]["remaining"] is None
    assert payload["limits"]["source"] == "unavailable"


def test_capability_routing_prefers_named_tool():
    catalog = {
        "openai": {"health": {"status": "ok"}, "capabilities": {"file_editing": True, "streaming": True}},
        "anthropic": {"health": {"status": "ok"}, "capabilities": {"file_editing": True, "streaming": True}},
        "xai": {"health": {"status": "missing"}, "capabilities": {"streaming": True}},
    }
    assert pick_provider("please review this", None, catalog) == "anthropic"
    assert pick_provider("use grok", "xai", catalog) == "xai"
    assert pick_provider("write a readme", None, catalog) in {"openai", "anthropic"}
