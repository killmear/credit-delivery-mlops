import os
from pathlib import Path

from fastapi.testclient import TestClient

os.environ["MODEL_DIR"] = str(Path(__file__).resolve().parents[1] / "artifacts")
from scoring.api import app, variant_for


def test_deterministic_routing():
    assert variant_for("client-a", 0) == "v1"
    assert variant_for("client-a", 100) == "v2"
    assert variant_for("client-a", 42) == variant_for("client-a", 42)
    assert len({variant_for(str(i), 50) for i in range(100)}) == 2


def test_inference_and_metrics():
    with TestClient(app) as client:
        assert client.get("/healthz").json()["versions"] == ["v1", "v2"]
        assert client.post("/predict", json={"assignment_id": "demo", "features": [10]}).status_code == 422
        result = client.post("/predict", json={"assignment_id": "demo", "features": [50000] + [0] * 18})
        assert result.status_code == 200 and 0 <= result.json()["probability"] <= 1
        assert "scoring_predictions_total" in client.get("/metrics").text
