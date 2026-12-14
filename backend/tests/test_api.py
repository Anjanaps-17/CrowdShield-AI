import pytest
from app import create_app
from app.services.latest_result import save_latest_result


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True

    # Start each test without stale AI results
    save_latest_result(None)

    with app.test_client() as test_client:
        yield test_client

    save_latest_result(None)


def test_health_endpoint(client):
    response = client.get("/health")

    assert response.status_code == 200
    data = response.get_json()
    assert data["status"] == "healthy"


def test_crowd_density_endpoint_without_video(client):
    response = client.get("/crowd-density")

    assert response.status_code == 200
    data = response.get_json()
    assert data["status"] == "no_data"
    assert "message" in data


def test_crowd_density_endpoint_with_video_result(client):
    save_latest_result({
        "status": "success",
        "video": "test.mp4",
        "crowd_count": 11,
        "density": "Low",
        "density_value": 0.0917,
        "peak_crowd_count": 15,
        "area_m2": 120.0,
        "zone_type": "open_area",
        "risk_level": "MEDIUM RISK",
        "bounding_boxes": [],
        "message": "Video processing completed",
    })

    response = client.get("/crowd-density")

    assert response.status_code == 200
    data = response.get_json()
    assert data["status"] == "success"
    assert data["crowd_count"] == 11
    assert data["density"] == "Low"
    assert data["density_value"] == 0.0917
    assert data["peak_crowd_count"] == 15
    assert data["area_m2"] == 120.0
    assert data["zone_type"] == "open_area"
    assert data["video"] == "test.mp4"


def test_risk_level_endpoint_without_video(client):
    response = client.get("/risk-level")

    assert response.status_code == 200
    data = response.get_json()
    assert data["status"] == "no_data"
    assert "message" in data


def test_risk_level_endpoint_with_video_result(client):
    save_latest_result({
        "status": "success",
        "video": "test.mp4",
        "crowd_count": 11,
        "density": "Low",
        "risk_level": "MEDIUM RISK",
        "model_risk_level": "Medium",
        "model_type": "experimental_random_forest",
        "density_value": 0.0917,
        "density_change": 0.02,
        "area_m2": 120.0,
        "zone_type": "open_area",
        "bounding_boxes": [],
        "message": "Video processing completed",
    })

    response = client.get("/risk-level")

    assert response.status_code == 200
    data = response.get_json()
    assert data["status"] == "success"
    assert data["risk_level"] == "MEDIUM RISK"
    assert data["model_risk_level"] == "Medium"
    assert data["model_type"] == "experimental_random_forest"
    assert data["density_value"] == 0.0917
    assert data["density_change"] == 0.02
    assert data["area_m2"] == 120.0
    assert data["zone_type"] == "open_area"
    assert data["video"] == "test.mp4"


def test_alerts_endpoint(client):
    response = client.get("/alerts")

    assert response.status_code == 200
    data = response.get_json()
    assert "alert" in data
    assert "priority" in data
    assert "zone" in data


def test_evacuation_endpoint(client):
    response = client.get("/evacuation-route")

    assert response.status_code == 200
    data = response.get_json()
    assert data["status"] == "route_found"
    assert data["route"] in {"Gate 1", "Gate 2"}
    assert data["estimated_time_minutes"] > 0
    assert len(data["path"]) >= 2


def test_risk_service_rejects_unknown_density():
    from app.services.risk_service import get_risk_level

    with pytest.raises(ValueError, match="Unsupported density category"):
        get_risk_level("Unknown")