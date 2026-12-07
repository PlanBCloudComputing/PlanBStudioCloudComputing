# Weather Provider Failure Demonstration

## Purpose

Demonstrate that the application handles an unavailable
weather provider without losing previously saved forecasts.

## Demonstration steps

1. Start the application using the normal configuration.
2. Create an event and fetch a live weather forecast.
3. Confirm that the forecast has been saved.
4. Stop the local Flask application.
5. Set `OPEN_METEO_BASE_URL` to `http://127.0.0.1:1`.
6. Restart the application and attempt a weather refresh.
7. Verify that the response returns HTTP 503,
   `upstream_unavailable`, a `Retry-After: 60` header
   and `cached_snapshot_id` in the response body.
8. Retrieve the cached forecast and confirm it remains available.
9. Restore the original provider configuration and restart
   the application.

## Cloud demonstration

A temporary Cloud Run deployment has been configured with
an unreachable weather provider:

https://planb-api-broken-127426028241.europe-west2.run.app

Select an event that already has a saved forecast and
attempt to fetch a new forecast. Verify that the expected
error response is returned and the cached forecast is preserved.

This deployment will be deleted after recording.

## Expected error responses

| Failure scenario | HTTP status | Error code |
|---|---|---|
| Provider unavailable | 503 | `upstream_unavailable` |
| Provider rate limiting | 503 | `upstream_rate_limited` |
| Unusable provider response | 502 | `upstream_bad_response` |

## Automated testing

The integration tests in `tests/test_weather.py` verify
weather provider failure handling. In particular,
`test_weather_failure_preserves_cache` verifies that
previously saved forecasts are preserved.

The live failure demonstration must be performed separately.
