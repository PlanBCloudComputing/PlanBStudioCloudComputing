from test_events import client, make_user, event_data

def activity_data():
    """Return sample activity information."""
    return {
        "title": "Rounders",
        "start_time": "12:00",
        "duration_minutes": 60,
        "outdoor": True,
        "max_precip_prob": 40,
        "max_wind_kmh": 30,
        "fallback_title": "Indoor games",
        "fallback_duration_minutes": 60,
    }

def test_activity_lifecycle(client):
    """Test creating, reading, updating and deleting an activity."""
    headers = make_user(client)
    response = client.post(
        "/api/v1/events",
        json=event_data(),
        headers=headers,
    )
    assert response.status_code == 201
    event_id = response.json["id"]
    url = f"/api/v1/events/{event_id}/activities"
    try:
        response = client.post(
            url, json=activity_data(), headers=headers
        )
        assert response.status_code == 201
        activity_id = response.json["id"]
        activity_url = f"/api/v1/activities/{activity_id}"
        response = client.get(url, headers=headers)
        assert response.status_code == 200
        assert len(response.json) == 1
        response = client.get(activity_url, headers=headers)
        assert response.status_code == 200
        assert response.json["title"] == "Rounders"
        response = client.patch(
            activity_url,
            json={"title": "Football"},
            headers=headers,
        )
        assert response.status_code == 200
        assert response.json["title"] == "Football"
        response = client.delete(activity_url, headers=headers)
        assert response.status_code == 204
        response = client.get(activity_url, headers=headers)
        assert response.status_code == 404
    finally:
        client.delete(
            f"/api/v1/events/{event_id}", headers=headers
        )

def test_invalid_activity(client):
    """Reject invalid activity durations and times."""
    headers = make_user(client)
    response = client.post(
        "/api/v1/events",
        json=event_data(),
        headers=headers,
    )
    assert response.status_code == 201
    event_id = response.json["id"]
    url = f"/api/v1/events/{event_id}/activities"
    try:
        data = activity_data()
        data["duration_minutes"] = 500
        response = client.post(url, json=data, headers=headers)
        assert response.status_code == 422
        data = activity_data()
        data["start_time"] = "23:30"
        response = client.post(url, json=data, headers=headers)
        assert response.status_code == 422
    finally:
        client.delete(
            f"/api/v1/events/{event_id}", headers=headers
        )

def test_activity_nonmember(client):
    """Prevent outsiders from accessing activities."""
    owner = make_user(client)
    outsider = make_user(client)
    response = client.post(
        "/api/v1/events",
        json=event_data(),
        headers=owner,
    )
    assert response.status_code == 201
    event_id = response.json["id"]
    url = f"/api/v1/events/{event_id}/activities"
    try:
        response = client.post(
            url, json=activity_data(), headers=owner
        )
        assert response.status_code == 201
        activity_id = response.json["id"]
        activity_url = f"/api/v1/activities/{activity_id}"
        response = client.get(activity_url, headers=outsider)
        assert response.status_code == 404
        response = client.patch(
            activity_url,
            json={"title": "Changed"},
            headers=outsider,
        )
        assert response.status_code == 404
        response = client.delete(activity_url, headers=outsider)
        assert response.status_code == 404
    finally:
        client.delete(
            f"/api/v1/events/{event_id}", headers=owner
        )