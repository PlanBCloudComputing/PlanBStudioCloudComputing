"""Unit tests for the forecast stress test engine."""

import random

from app import stress


def example_data():
    """Create a simple activity, plan and forecast."""

    activities = [{
        "id": "activity-1",
        "title": "Rounders",
        "outdoor": True,
        "duration_minutes": 60,
        "max_precip_prob": 40,
        "max_wind_kmh": 30,
    }]

    plans = [{
        "id": "plan-1",
        "label": "Original Plan",
        "items": [{
            "activity_id": "activity-1",
            "start_time": "12:00",
            "use_fallback": False,
        }],
    }]

    forecast = {
        "time": ["2026-12-07T12:00"],
        "precipitation_probability": [20],
        "wind_speed_10m": [25],
        "temperature_2m": [10],
    }

    return activities, plans, forecast


def test_known_robustness(monkeypatch):
    """Check the hand-calculated 75% robustness example."""

    activities, plans, forecast = example_data()

    speeds = iter([20, 30, 35, 25])

    def simulated_forecast(forecast, rng):
        return {
            **forecast,
            "wind_speed_10m": [next(speeds)],
        }

    monkeypatch.setattr(
        stress, "perturb_forecast", simulated_forecast
    )

    results = stress.run_comparison(
        activities, plans, forecast, 4, 123
    )

    assert results[0]["share_within_tolerance"] == 0.75
    assert results[0]["weakest_activity"]["share_failing"] == 0.25


def test_all_fail(monkeypatch):
    """Check that every simulation failing produces 0%."""

    activities, plans, forecast = example_data()

    monkeypatch.setattr(
        stress,
        "perturb_forecast",
        lambda forecast, rng: {
            **forecast,
            "wind_speed_10m": [50],
        },
    )

    results = stress.run_comparison(
        activities, plans, forecast, 10, 123
    )

    assert results[0]["share_within_tolerance"] == 0


def test_all_pass(monkeypatch):
    """Check that every simulation passing produces 100%."""

    activities, plans, forecast = example_data()

    monkeypatch.setattr(
        stress,
        "perturb_forecast",
        lambda forecast, rng: forecast,
    )

    results = stress.run_comparison(
        activities, plans, forecast, 10, 123
    )

    assert results[0]["share_within_tolerance"] == 1
    assert results[0]["weakest_activity"] is None


def test_reproducibility():
    """Check that identical inputs and seeds reproduce results."""

    activities, plans, forecast = example_data()

    first = stress.run_comparison(
        activities, plans, forecast, 500, 123
    )

    second = stress.run_comparison(
        activities, plans, forecast, 500, 123
    )

    assert first == second


def test_perturbation_bounds():
    """Check that simulated weather values remain valid."""

    _, _, forecast = example_data()

    rng = random.Random(123)

    for _ in range(100):
        simulated = stress.perturb_forecast(forecast, rng)

        assert all(
            0 <= value <= 100
            for value in simulated["precipitation_probability"]
        )

        assert all(
            value >= 0
            for value in simulated["wind_speed_10m"]
        )

        assert simulated["temperature_2m"] == forecast["temperature_2m"]


def test_indoor_fallback():
    """Check that an indoor fallback avoids weather exposure."""

    activities, plans, forecast = example_data()

    plans[0]["items"][0]["use_fallback"] = True

    forecast["wind_speed_10m"] = [100]

    results = stress.run_comparison(
        activities, plans, forecast, 100, 123
    )

    assert results[0]["share_within_tolerance"] == 1


def test_exposure_minutes():
    """Check that unsuitable weather produces exposure minutes."""

    activities, plans, forecast = example_data()

    forecast["wind_speed_10m"] = [50]

    exposure = stress.activity_exposure(
        activities[0],
        plans[0]["items"][0],
        forecast,
    )

    assert exposure == 60