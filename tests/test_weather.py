"""Tests for the Open-Meteo weather adapter."""
import pytest
from unittest.mock import Mock
from app import weather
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