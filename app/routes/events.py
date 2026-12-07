
"""API routes for creating, retrieving, updating and deleting events."""
import uuid
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from flask import Blueprint, g, jsonify, request
from psycopg.errors import ForeignKeyViolation
from psycopg.rows import dict_row
from app import db
from app.auth import api_error, require_auth, require_role, role_to_pool
bp = Blueprint("events", __name__, url_prefix="/api/v1")

EVENT_FIELDS = (
    "title",
    "event_date",
    "timezone",
    "venue_name",
    "venue_lat",
    "venue_lon",
)

def serialize_event(event):
    """Convert event dates and timestamps to ISO format."""
    for field in ("event_date", "created_at", "updated_at"):
        if field in event and event[field] is not None:
            event[field] = event[field].isoformat()
    return event

def validate_event(data, partial=False):
    """Validate event fields before saving them to the database."""
    if not isinstance(data, dict):
        return "Expected a JSON object"
    if not partial:
        for field in EVENT_FIELDS:
            if field not in data:
                return f"Missing required field: {field}"
    for field in data:
        if field not in EVENT_FIELDS:
            return f"Unknown field: {field}"
    for field in ("title", "venue_name", "timezone"):
        if field in data:
            if not isinstance(data[field], str) or not data[field].strip():
                return f"{field} must be a non-empty string"
    if "event_date" in data:
        try:
            event_date = date.fromisoformat(data["event_date"])
            if event_date < datetime.now(timezone.utc).date():
                return "Event date cannot be in the past"
        except (ValueError, TypeError):
            return "Invalid event date"
    if "timezone" in data:
        try:
            ZoneInfo(data["timezone"])
        except (ZoneInfoNotFoundError, ValueError):
            return "Invalid timezone"
    for field, limit in (("venue_lat", 90), ("venue_lon", 180)):
        if field in data:
            value = data[field]
            if type(value) not in (int, float):
                return f"{field} must be a number"
            if not -limit <= value <= limit:
                return f"{field} is outside the valid range"
    return None
@bp.post("/events")
@require_auth
def create_event():
    """Create an event and assign its creator the organiser role."""
    data = request.get_json(silent=True)
    if data is None:
        return api_error(400, "bad_request", "Expected valid JSON")
    error = validate_event(data)
    if error:
        return api_error(422, "validation_error", error)
    event_id = str(uuid.uuid4())
    with db.get_conn("organiser", g.user_id) as conn:
        conn.execute(
            """
            INSERT INTO events
            (id, owner_id, title, event_date, timezone,
             venue_name, venue_lat, venue_lon)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                event_id,
                g.user_id,
                data["title"],
                data["event_date"],
                data["timezone"],
                data["venue_name"],
                data["venue_lat"],
                data["venue_lon"],
            ),
        )
        conn.execute(
            """
            INSERT INTO event_members (event_id, user_id, role)
            VALUES (%s, %s, 'organiser')
            """,
            (event_id, g.user_id),
        )
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT * FROM events WHERE id = %s",
                (event_id,),
            )
            event = cur.fetchone()
    event["role"] = "organiser"
    response = jsonify(serialize_event(event))
    response.status_code = 201
    response.headers["Location"] = f"/api/v1/events/{event_id}"
    return response

@bp.get("/events")
@require_auth
def list_events():
    """List events that the current user belongs to."""
    try:
        limit = int(request.args.get("limit", 50))
        offset = int(request.args.get("offset", 0))

        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError
    except ValueError:
        return api_error(422, "validation_error", "Invalid pagination")

    with db.get_conn("viewer", g.user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT e.*, m.role
                FROM events e
                JOIN event_members m ON e.id = m.event_id
                WHERE m.user_id = %s
                ORDER BY e.created_at DESC, e.id
                LIMIT %s OFFSET %s
                """,
                (g.user_id, limit, offset),
            )
            events = cur.fetchall()
    return jsonify([serialize_event(event) for event in events])


@bp.get("/events/<event_id>")
@require_role("viewer")
def get_event(event_id):
    """Return a single event to one of its members."""
    with db.get_conn(role_to_pool(g.role), g.user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT * FROM events WHERE id = %s",
                (event_id,),
            )
            event = cur.fetchone()
    if event is None:
        return api_error(404, "not_found", "Event not found")
    event["role"] = g.role
    return jsonify(serialize_event(event))


@bp.patch("/events/<event_id>")
@require_role("editor")
def update_event(event_id):
    """Allow editors and organisers to update an event."""
    data = request.get_json(silent=True)
    if data is None:
        return api_error(400, "bad_request", "Expected valid JSON")
    error = validate_event(data, partial=True)

    if error:
        return api_error(422, "validation_error", error)
    if not data:
        return api_error(422, "validation_error", "No fields to update")
    fields = [field for field in EVENT_FIELDS if field in data]
    assignments = ", ".join(f"{field} = %s" for field in fields)
    values = [data[field] for field in fields]
    with db.get_conn(role_to_pool(g.role), g.user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                f"""
                UPDATE events
                SET {assignments}, updated_at = now()
                WHERE id = %s
                RETURNING *
                """,
                (*values, event_id),
            )
            event = cur.fetchone()
    if event is None:
        return api_error(404, "not_found", "Event not found")
    event["role"] = g.role
    return jsonify(serialize_event(event))
@bp.delete("/events/<event_id>")
@require_role("organiser")
def delete_event(event_id):
    """Delete an event unless it has recorded decisions."""
    try:
        with db.get_conn("organiser", g.user_id) as conn:
            result = conn.execute(
                "DELETE FROM events WHERE id = %s",
                (event_id,),
            )
            if result.rowcount == 0:
                return api_error(404, "not_found", "Event not found")
    except ForeignKeyViolation:
        return api_error(
            409,
            "conflict",
            "Cannot delete an event with recorded decisions",
        )
    return "", 204