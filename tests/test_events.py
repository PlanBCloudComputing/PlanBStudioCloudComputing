import uuid
from datetime import date, timedelta
import pytest
from app import create_app
@pytest.fixture
def client():
    """Create a Flask test client."""
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()

def make_user(client):
    """Register and log in a unique test user."""
    email = f"test-{uuid.uuid4().hex}@example.com"
    password = "test-password-123"
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "display_name": "Test User",
            "password": password,
        },
    )
    assert response.status_code == 201
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200
    token = response.json["access_token"]
    return {"Authorization": f"Bearer {token}"}

def event_data():
    """Return valid sample event information."""
    return {
        "title": "Outdoor Festival",
        "event_date": (date.today() + timedelta(days=1)).isoformat(),
        "timezone": "Europe/London",
        "venue_name": "Victoria Park",
        "venue_lat": 51.536,
        "venue_lon": -0.039,
    }

def test_event_lifecycle(client):
    """Test creating, listing, viewing, editing and deleting an event."""
    headers = make_user(client)
    response = client.post(
        "/api/v1/events",
        json=event_data(),
        headers=headers,
    )
    assert response.status_code == 201
    assert response.json["role"] == "organiser"
    event_id = response.json["id"]
    url = f"/api/v1/events/{event_id}"
    response = client.get("/api/v1/events", headers=headers)
    assert response.status_code == 200
    assert any(event["id"] == event_id for event in response.json)
    response = client.get(url, headers=headers)
    assert response.status_code == 200
    assert response.json["title"] == "Outdoor Festival"
    response = client.patch(
        url,
        json={"title": "Updated Festival"},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json["title"] == "Updated Festival"
    response = client.delete(url, headers=headers)
    assert response.status_code == 204
    response = client.get(url, headers=headers)
    assert response.status_code == 404

def test_invalid_event(client):
    """Reject an event with invalid coordinates."""
    headers = make_user(client)
    data = event_data()
    data["venue_lat"] = 999
    response = client.post(
        "/api/v1/events",
        json=data,
        headers=headers,
    )
    assert response.status_code == 422

def test_unauthenticated_user(client):
    """Reject requests without a login token."""
    response = client.get("/api/v1/events")
    assert response.status_code == 401

def test_non_member_access(client):
    """Prevent non-members from accessing another user's event."""
    owner = make_user(client)
    outsider = make_user(client)
    response = client.post(
        "/api/v1/events",
        json=event_data(),
        headers=owner,
    )
    assert response.status_code == 201
    event_id = response.json["id"]
    url = f"/api/v1/events/{event_id}"
    try:
        response = client.get(url, headers=outsider)
        assert response.status_code == 404
        response = client.patch(
            url,
            json={"title": "Unauthorised change"},
            headers=outsider,
        )
        assert response.status_code == 404
        response = client.delete(url, headers=outsider)
        assert response.status_code == 404
    finally:
        client.delete(url, headers=owner)