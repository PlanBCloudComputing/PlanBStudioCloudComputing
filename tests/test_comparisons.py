"""Integration tests for forecast comparison endpoints."""

from test_events import client, make_user, event_data
from test_activities import activity_data


def test_comparison_lifecycle(client, monkeypatch):
    """Run, save and retrieve a forecast comparison."""

    headers = make_user(client)

    response = client.post(
        "/api/v1/events",
        json=event_data(),
        headers=headers,
    )
    assert response.status_code == 201

    event_id = response.json["id"]
    event_url = f"/api/v1/events/{event_id}"

    try:
        response = client.post(
            event_url + "/activities",
            json=activity_data(),
            headers=headers,
        )
        assert response.status_code == 201
        activity_id = response.json["id"]

        response = client.post(
            event_url + "/plans",
            json={"label": "Original Plan"},
            headers=headers,
        )
        assert response.status_code == 201
        plan_id = response.json["id"]

        response = client.post(
            f"/api/v1/plans/{plan_id}/items",
            json={
                "activity_id": activity_id,
                "start_time": "12:00",
                "use_fallback": False,
            },
            headers=headers,
        )
        assert response.status_code == 201

        comparison_data = {
            "plan_ids": [plan_id],
            "runs": 100,
            "seed": 123,
        }

        response = client.post(
            event_url + "/comparisons",
            json=comparison_data,
            headers=headers,
        )
        assert response.status_code == 409

        forecast = {
            "hourly": {
                "time": [
                    f"{event_data()['event_date']}T{hour:02d}:00"
                    for hour in range(24)
                ],
                "precipitation_probability": [20] * 24,
                "precipitation": [0.1] * 24,
                "wind_speed_10m": [25] * 24,
                "temperature_2m": [10] * 24,
            }
        }

        monkeypatch.setattr(
            "app.weather.fetch_forecast",
            lambda *args: forecast,
        )

        response = client.post(
            event_url + "/weather/refresh",
            headers=headers,
        )
        assert response.status_code == 201
        snapshot_id = response.json["id"]

        response = client.post(
            event_url + "/comparisons",
            json=comparison_data,
            headers=headers,
        )
        assert response.status_code == 201

        comparison = response.json
        comparison_id = comparison["id"]

        assert comparison["seed"] == 123
        assert comparison["runs"] == 100
        assert comparison["method_version"] == "v1"
        assert comparison["snapshot_id"] == snapshot_id

        score = comparison["results"][0]["share_within_tolerance"]
        assert 0 <= score <= 1

        response = client.get(
            f"/api/v1/comparisons/{comparison_id}",
            headers=headers,
        )
        assert response.status_code == 200
        assert response.json == comparison

        response = client.get(
            event_url + "/comparisons",
            headers=headers,
        )
        assert response.status_code == 200
        assert len(response.json) == 1

        response = client.post(
            event_url + "/comparisons",
            json=comparison_data,
            headers=headers,
        )
        assert response.status_code == 201
        assert response.json["results"] == comparison["results"]

        outsider = make_user(client)

        response = client.get(
            f"/api/v1/comparisons/{comparison_id}",
            headers=outsider,
        )
        assert response.status_code == 404

    finally:
        client.delete(event_url, headers=headers)


def test_invalid_comparison(client):
    """Reject invalid simulation counts and plan selections."""

    headers = make_user(client)

    response = client.post(
        "/api/v1/events",
        json=event_data(),
        headers=headers,
    )
    assert response.status_code == 201

    event_id = response.json["id"]
    event_url = f"/api/v1/events/{event_id}"

    try:
        response = client.post(
            event_url + "/plans",
            json={"label": "Plan A"},
            headers=headers,
        )
        assert response.status_code == 201
        plan_id = response.json["id"]

        for runs in (99, 5001, -1):
            response = client.post(
                event_url + "/comparisons",
                json={
                    "plan_ids": [plan_id],
                    "runs": runs,
                },
                headers=headers,
            )
            assert response.status_code == 422

        response = client.post(
            event_url + "/comparisons",
            json={"plan_ids": []},
            headers=headers,
        )
        assert response.status_code == 422

    finally:
        client.delete(event_url, headers=headers)