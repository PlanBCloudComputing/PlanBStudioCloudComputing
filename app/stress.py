"""Forecast perturbation and plan robustness calculations."""

import random
from datetime import time

METHOD_VERSION = "v1"


def perturb_forecast(forecast, rng):
    """Generate a randomly altered version of the saved forecast."""

    size = len(forecast["time"])
    shift = rng.choice([-2, -1, 0, 1, 2])

    precipitation = []
    wind = []

    for i in range(size):
        index = max(0, min(size - 1, i - shift))

        rain_value = (
            forecast["precipitation_probability"][index]
            + rng.gauss(0, 15)
        )

        wind_value = (
            forecast["wind_speed_10m"][index]
            * rng.gauss(1, 0.2)
        )

        precipitation.append(
            max(0, min(100, rain_value))
        )

        wind.append(max(0, wind_value))

    return {
        **forecast,
        "precipitation_probability": precipitation,
        "wind_speed_10m": wind,
    }


def activity_exposure(activity, item, forecast):
    """Calculate minutes outside an activity's weather tolerances."""

    if not activity["outdoor"] or item["use_fallback"]:
        return 0

    start = item["start_time"]

    if isinstance(start, str):
        start = time.fromisoformat(start)

    start_minutes = start.hour * 60 + start.minute
    end_minutes = start_minutes + activity["duration_minutes"]

    exposure = 0
    covered = 0

    for i, timestamp in enumerate(forecast["time"]):
        hour = time.fromisoformat(timestamp.split("T")[1])

        hour_start = hour.hour * 60 + hour.minute
        hour_end = hour_start + 60

        overlap = max(
            0,
            min(end_minutes, hour_end)
            - max(start_minutes, hour_start),
        )

        if overlap == 0:
            continue

        covered += overlap

        rain = forecast["precipitation_probability"][i]
        wind = forecast["wind_speed_10m"][i]

        if (
            rain > activity["max_precip_prob"]
            or wind > activity["max_wind_kmh"]
        ):
            exposure += overlap

    if covered != activity["duration_minutes"]:
        raise ValueError(
            "Forecast does not fully cover activity"
        )

    return exposure


def run_comparison(activities, plan_items, forecast, runs, seed):
    """Compare plans using identical seeded forecast variations."""

    if type(runs) is not int or runs < 1:
        raise ValueError("Runs must be a positive integer")

    rng = random.Random(seed)

    activity_lookup = {
        str(activity["id"]): activity
        for activity in activities
    }

    results = []
    prepared_plans = []

    for plan in plan_items:
        items = []

        for item in plan["items"]:
            activity = activity_lookup[
                str(item["activity_id"])
            ]
            items.append((activity, item))

        prepared_plans.append(items)

        exposure = sum(
            activity_exposure(activity, item, forecast)
            for activity, item in items
        )

        results.append({
            "plan_id": str(plan["id"]),
            "label": plan["label"],
            "exposure_minutes_forecast": exposure,
            "successful_runs": 0,
            "failures": {
                str(activity["id"]): 0
                for activity, item in items
            },
        })

    for _ in range(runs):
        simulated = perturb_forecast(forecast, rng)

        for index, items in enumerate(prepared_plans):
            plan_passed = True

            for activity, item in items:
                exposure = activity_exposure(
                    activity, item, simulated
                )

                if exposure > 0:
                    plan_passed = False

                    activity_id = str(activity["id"])

                    results[index]["failures"][activity_id] += 1

            if plan_passed:
                results[index]["successful_runs"] += 1

    for result in results:
        successful = result.pop("successful_runs")
        failures = result.pop("failures")

        result["share_within_tolerance"] = successful / runs

        result["activity_breakdown"] = [
            {
                "id": activity_id,
                "title": activity_lookup[activity_id]["title"],
                "share_failing": count / runs,
            }
            for activity_id, count in failures.items()
        ]

        if failures and max(failures.values()) > 0:
            weakest_id = max(failures, key=failures.get)

            result["weakest_activity"] = {
                "id": weakest_id,
                "title": activity_lookup[weakest_id]["title"],
                "share_failing": failures[weakest_id] / runs,
            }

        else:
            result["weakest_activity"] = None

    return results