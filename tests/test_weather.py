"""Tests for the Open-Meteo weather adapter."""
import pytest
from unittest.mock import Mock
from app import weather
from test_events import client, make_user, event_data

def test_invalid_weather_request(monkeypatch):
    """Check that an invalid provider response raises an error."""
    response = Mock()
    response.status_code = 400
    monkeypatch.setattr(
        weather.requests, "get",
        lambda *args, **kwargs: response
    )
    with pytest.raises(weather.UpstreamBadResponse):
        weather.fetch_forecast(999, -0.1278, "2026-12-06")


def test_rate_limit(monkeypatch):
    """Check that a 429 response raises a rate limit error."""
    response = Mock()
    response.status_code = 429
    monkeypatch.setattr(
        weather.requests, "get",
        lambda *args, **kwargs: response
    )
    with pytest.raises(weather.UpstreamRateLimited):
        weather.fetch_forecast(51.5074, -0.1278, "2026-12-06")


def test_connection_failure(monkeypatch):
    """Check that connection failures are retried twice."""
    request = Mock(side_effect=weather.requests.ConnectionError)
    monkeypatch.setattr(weather.requests, "get", request)
    monkeypatch.setattr(weather.time, "sleep", lambda seconds: None)
    with pytest.raises(weather.UpstreamUnavailable):
        weather.fetch_forecast(51.5074, -0.1278, "2026-12-06")
    assert request.call_count == 3


def test_valid_forecast(monkeypatch):
    """Check that valid forecast data is returned correctly."""
    import json
    from pathlib import Path
    data = json.loads(
        Path("docs/samples/open-meteo-sample.json").read_text(encoding="utf-8")
    )
    response = Mock()
    response.status_code = 200
    response.json.return_value = data
    monkeypatch.setattr(
        weather.requests, "get",
        lambda *args, **kwargs: response
    )
    result = weather.fetch_forecast(
        51.5074, -0.1278, "2026-12-06"
    )
    assert result == data


def test_invalid_forecast(monkeypatch):
    """Check that incomplete forecast data is rejected."""
    response = Mock()
    response.status_code = 200
    response.json.return_value = {"hourly": {}}
    monkeypatch.setattr(
        weather.requests, "get",
        lambda *args, **kwargs: response
    )
    with pytest.raises(weather.UpstreamBadResponse):
        weather.fetch_forecast(51.5074, -0.1278, "2026-12-06")



def test_weather_snapshot(client, monkeypatch):
    """Test refreshing and retrieving a saved forecast."""
    headers = make_user(client)
    response = client.post(
        "/api/v1/events",
        json=event_data(),
        headers=headers,
    )
    assert response.status_code == 201
    event_id = response.json["id"]
    url = f"/api/v1/events/{event_id}/weather"
    forecast = {
        "hourly": {
            "time": ["2026-12-07T12:00"],
            "precipitation_probability": [20],
            "precipitation": [0.1],
            "wind_speed_10m": [15],
            "temperature_2m": [10],
        }
    }
    calls = []
    def mock_forecast(*args):
        calls.append(args)
        return forecast
    monkeypatch.setattr(
        "app.weather.fetch_forecast", mock_forecast
    )
    try:
        response = client.get(url, headers=headers)
        assert response.status_code == 404
        response = client.post(
            url + "/refresh", headers=headers
        )
        assert response.status_code == 201
        snapshot_id = response.json["id"]
        response = client.get(url, headers=headers)
        assert response.status_code == 200
        assert response.json["source"] == "cache"
        assert response.json["id"] == snapshot_id
        assert response.json["hourly"] == forecast["hourly"]
        assert len(calls) == 1
    finally:
        client.delete(
            f"/api/v1/events/{event_id}",
            headers=headers,
        )

@pytest.mark.parametrize(
    "exception, expected_status, expected_error",
    [
        (
            weather.UpstreamRateLimited,
            503,
            "upstream_rate_limited",
        ),
        (
            weather.UpstreamUnavailable,
            503,
            "upstream_unavailable",
        ),
        (
            weather.UpstreamBadResponse,
            502,
            "upstream_bad_response",
        ),
    ],
)
def test_weather_failure_preserves_cache(
    client, monkeypatch, exception,
    expected_status, expected_error
):
    """Verify provider failures preserve the saved forecast."""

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
        forecast = {
            "hourly": {
                "time": [
                    f"{event_data()['event_date']}T12:00"
                ],
                "precipitation_probability": [20],
                "precipitation": [0.1],
                "wind_speed_10m": [15],
                "temperature_2m": [10],
            }
        }

        monkeypatch.setattr(
            weather,
            "fetch_forecast",
            lambda *args: forecast,
        )

        response = client.post(
            event_url + "/weather/refresh",
            headers=headers,
        )

        assert response.status_code == 201
        snapshot_id = response.json["id"]

        def failed_forecast(*args):
            raise exception("Simulated provider failure")

        monkeypatch.setattr(
            weather,
            "fetch_forecast",
            failed_forecast,
        )

        response = client.post(
            event_url + "/weather/refresh",
            headers=headers,
        )

        assert response.status_code == expected_status
        assert response.json["error"] == expected_error
        assert response.json["cached_snapshot_id"] == snapshot_id

        if expected_status == 503:
            assert response.headers["Retry-After"] == "60"

        response = client.get(
            event_url + "/weather",
            headers=headers,
        )

        assert response.status_code == 200
        assert response.json["id"] == snapshot_id
        assert response.json["source"] == "cache"
        assert response.json["hourly"] == forecast["hourly"]

    finally:
        client.delete(event_url, headers=headers)