"""Weather snapshot retrieval and refresh endpoints."""
import uuid
from datetime import datetime, timedelta, timezone
from flask import Blueprint, g, jsonify
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from app import db, weather
from app.auth import api_error, require_role, role_to_pool
bp = Blueprint("weather", __name__, url_prefix="/api/v1")
CACHE_MINUTES = 60

def latest_snapshot(event_id):
    """Retrieve the most recent saved forecast."""
    with db.get_conn(role_to_pool(g.role), g.user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT * FROM weather_snapshots
                WHERE event_id = %s
                ORDER BY fetched_at DESC, id DESC
                LIMIT 1
                """,
                (event_id,),
            )
            return cur.fetchone()

def serialize_snapshot(snapshot, source):
    """Convert a saved snapshot into an API response."""
    return {
        "id": str(snapshot["id"]),
        "event_id": str(snapshot["event_id"]),
        "source": source,
        "fetched_at": snapshot["fetched_at"].isoformat(),
        "expires_at": snapshot["expires_at"].isoformat(),
        "hourly": snapshot["hourly"],
    }

def weather_error(status, code, message, cached):
    """Return a provider error with cached snapshot details."""
    body = {"error": code, "message": message}
    if cached is not None:
        body["cached_snapshot_id"] = str(cached["id"])
    response = jsonify(body)
    response.status_code = status
    if status == 503:
        response.headers["Retry-After"] = "60"
    return response

@bp.get("/events/<event_id>/weather")
@require_role("viewer")
def get_weather(event_id):
    """Return the latest cached weather snapshot."""
    snapshot = latest_snapshot(event_id)
    if snapshot is None:
        return api_error(
            404, "not_found", "No weather snapshot exists"
        )
    return jsonify(serialize_snapshot(snapshot, "cache"))

@bp.post("/events/<event_id>/weather/refresh")
@require_role("editor")
def refresh_weather(event_id):
    """Fetch and store a new weather forecast."""
    with db.get_conn(role_to_pool(g.role), g.user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT event_date, venue_lat, venue_lon
                FROM events WHERE id = %s
                """,
                (event_id,),
            )
            event = cur.fetchone()
    if event is None:
        return api_error(404, "not_found", "Event not found")
    today = datetime.now(timezone.utc).date()
    if not today <= event["event_date"] <= today + timedelta(days=14):
        return api_error(
            422,
            "validation_error",
            "Event date must be within the next 14 days",
        )
    cached = latest_snapshot(event_id)
    try:
        forecast = weather.fetch_forecast(
            event["venue_lat"],
            event["venue_lon"],
            event["event_date"],
        )
    except weather.UpstreamRateLimited:
        return weather_error(
            503, "upstream_rate_limited",
            "Weather provider rate limit reached", cached
        )
    except weather.UpstreamUnavailable:
        return weather_error(
            503, "upstream_unavailable",
            "Weather provider unavailable", cached
        )
    except weather.UpstreamBadResponse:
        return weather_error(
            502, "upstream_bad_response",
            "Invalid weather provider response", cached
        )
    snapshot_id = uuid.uuid4()
    fetched_at = datetime.now(timezone.utc)
    expires_at = fetched_at + timedelta(minutes=CACHE_MINUTES)
    with db.get_conn("weather_ingest", g.user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                INSERT INTO weather_snapshots
                    (id, event_id, fetched_at, expires_at, hourly)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING *
                """,
                (
                    snapshot_id,
                    event_id,
                    fetched_at,
                    expires_at,
                    Jsonb(forecast["hourly"]),
                ),
            )
            snapshot = cur.fetchone()
    response = jsonify(serialize_snapshot(snapshot, "live"))
    response.status_code = 201
    response.headers["Location"] = (
        f"/api/v1/events/{event_id}/weather"
    )
    return response