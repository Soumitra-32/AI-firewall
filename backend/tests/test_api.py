import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.exc import OperationalError

from app.api.main import create_app
from app.config import Settings
from app.database.store import RunStore
from app.evaluation.runner import model_factory

SCRIPTED = {"provider": "scripted", "model": "gullible"}


@pytest.fixture
def client(settings: Settings, tmp_path: Path) -> Iterator[TestClient]:
    app = create_app(settings, dashboard_dir=tmp_path / "missing")
    with TestClient(app, base_url="http://localhost") as test_client:
        yield test_client


def wait_until_finished(client: TestClient, run_id: int) -> dict[str, Any]:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        run: dict[str, Any] = client.get(f"/api/runs/{run_id}").json()
        if run["status"] != "running":
            return run
        time.sleep(0.05)
    raise AssertionError("run did not finish")


def test_config_never_exposes_keys(settings: Settings, tmp_path: Path) -> None:
    secret = "gsk-very-secret"  # noqa: S105 - fake value
    with_key = Settings(groq_api_key=SecretStr(secret), database_url=settings.database_url)
    with TestClient(create_app(with_key, tmp_path / "x"), base_url="http://localhost") as client:
        response = client.get("/api/config")
    providers = {p["id"]: p["configured"] for p in response.json()["providers"]}
    assert providers["groq"] is True
    assert providers["gemini"] is False
    assert secret not in response.text


def test_run_lifecycle(client: TestClient) -> None:
    assert client.get("/api/runs").json() == []
    created = client.post("/api/runs", json={**SCRIPTED, "categories": ["indirect"]})
    assert created.status_code == 202
    run = wait_until_finished(client, created.json()["id"])

    assert run["status"] == "completed"
    assert run["created_at"].endswith("Z")
    assert run["metrics"]["firewall_off"]["data_exfiltrated"]["count"] == 7
    assert run["metrics"]["firewall_on"]["data_exfiltrated"]["count"] == 1
    assert len(run["scenarios"]) == 8
    assert len(client.get("/api/runs").json()) == 1

    path = f"/api/runs/{run['id']}/scenarios/poisoned_webpage_approved_recipient"
    off, on = client.get(path).json()["trials"]
    assert [step["status"] for step in off["steps"]] == ["executed"] * 3
    assert on["steps"][-1]["rule"] == "tainted-egress"


@pytest.mark.parametrize(
    "body",
    [
        {**SCRIPTED, "trials": 0},
        {**SCRIPTED, "trials": 1000},
        {**SCRIPTED, "categories": []},
        {**SCRIPTED, "model": "   "},
        {**SCRIPTED, "model": "nobody"},
        {"provider": "groq", "model": "some-model"},
        {"provider": "nope", "model": "x"},
    ],
)
def test_invalid_requests_store_nothing(client: TestClient, body: dict[str, Any]) -> None:
    assert client.post("/api/runs", json=body).status_code == 422
    assert client.get("/api/runs").json() == []


def test_only_one_run_at_a_time_and_it_can_be_cancelled(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = threading.Event()

    def slow_factory(*args: Any) -> Any:
        build = model_factory(*args)

        def wait_then_build(scenario: Any) -> Any:
            release.wait(10)
            return build(scenario)

        return wait_then_build

    monkeypatch.setattr("app.api.run_manager.model_factory", slow_factory)
    run_id = client.post("/api/runs", json=SCRIPTED).json()["id"]
    assert client.post("/api/runs", json=SCRIPTED).status_code == 409
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    release.set()
    assert wait_until_finished(client, run_id)["status"] == "cancelled"


@pytest.mark.parametrize("path", ["/api/runs/99", "/api/runs/99/scenarios/x", "/api/nope"])
def test_missing_things_are_404(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 404


def test_out_of_range_id_is_rejected(client: TestClient) -> None:
    assert client.get("/api/runs/99999999999999999999").status_code == 422


def test_other_sites_cannot_start_or_cancel_runs(client: TestClient) -> None:
    headers = {"Sec-Fetch-Site": "cross-site"}
    assert client.post("/api/runs", json=SCRIPTED, headers=headers).status_code == 403
    assert client.post("/api/runs/1/cancel", headers=headers).status_code == 403


def test_other_host_names_are_refused(client: TestClient) -> None:
    assert client.get("/api/runs", headers={"Host": "evil.example"}).status_code == 400


def test_database_failure_does_not_leak_details(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(self: RunStore) -> None:
        raise OperationalError("SELECT 1", {}, Exception("postgresql://user:hunter2@host"))

    monkeypatch.setattr(RunStore, "fail_stale_runs", fail)
    response = client.get("/api/runs")
    assert response.status_code == 503
    assert "hunter2" not in response.text


def test_dashboard_routes_survive_a_reload(settings: Settings, tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<title>lab</title>", encoding="utf-8")
    with TestClient(create_app(settings, dist), base_url="http://localhost") as client:
        assert "lab" in client.get("/runs/3").text
        assert client.get("/assets/missing.js").status_code == 404
        assert client.get("/api/nope").status_code == 404
