
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_root_endpoint():
    """
    Verify that the root endpoint responds properly.
    """

    response = client.get("/")

    assert response.status_code == 200

    data = response.json()

    assert data["application"] == "GeoFarmX"

    assert data["message"] == "Welcome to GeoFarmX API"


def test_health_endpoint():
    """
    Verify the backend health-check endpoint.
    """

    response = client.get("/api/v1/system/health")

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "healthy"

    assert data["application"] == "GeoFarmX"

    assert "timestamp" in data


def test_application_info():
    """
    Verify the application information endpoint.
    """

    response = client.get("/api/v1/system/info")

    assert response.status_code == 200

    data = response.json()

    assert data["name"] == "GeoFarmX"

    assert data["academic_phase"] == "Phase 1"

    assert len(data["planned_modules"]) == 10


def test_invalid_endpoint():
    """
    Verify that nonexistent endpoints return HTTP 404.
    """

    response = client.get("/api/v1/invalid")

    assert response.status_code == 404


def test_openapi_documentation():
    """
    Verify that the OpenAPI specification is available.
    """

    response = client.get("/openapi.json")

    assert response.status_code == 200

    schema = response.json()

    assert schema["info"]["title"] == "GeoFarmX API"

    assert "/api/v1/system/health" in schema["paths"]


def test_frontend_cors():
    """
    Verify that the permitted frontend can
    communicate with the API.
    """

    response = client.options(
        "/api/v1/system/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200

    assert (
        response.headers["access-control-allow-origin"]
        == "http://localhost:5173"
    )


def test_cors_unapproved_origin():
    """
    Verify that an unapproved origin is not
    granted CORS permission.
    """

    response = client.options(
        "/api/v1/system/health",
        headers={
            "Origin": "https://unapproved.example",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert (
        "access-control-allow-origin"
        not in response.headers
    )
