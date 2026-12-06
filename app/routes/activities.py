"""Activity CRUD endpoints and activity lead permissions."""
import re
import uuid
from datetime import time, timezone
from flask import Blueprint, g, jsonify, request
from psycopg.errors import ForeignKeyViolation
from psycopg.rows import dict_row
from app import db
from app.auth import api_error, require_auth, require_role, role_to_pool
bp = Blueprint("activities", __name__, url_prefix="/api/v1")
ACTIVITY_FIELDS = (
    "title",
    "start_time",
    "duration_minutes",
    "outdoor",
    "max_precip_prob",
    "max_wind_kmh",
    "lead_user_id",
    "fallback_title",
    "fallback_duration_minutes",
    "notes",
)
LEAD_FIELDS = {
    "title",
    "notes",
    "duration_minutes",
    "max_precip_prob",
    "max_wind_kmh",
    "fallback_title",
    "fallback_duration_minutes",
}
DEFAULTS = {
    "outdoor": False,
    "max_precip_prob": 100,
    "max_wind_kmh": 120,
    "lead_user_id": None,
    "fallback_title": None,
    "fallback_duration_minutes": None,
    "notes": None,
}

def serialize_activity(activity):
    """Convert database values into JSON-friendly values."""
    activity = dict(activity)
    activity["start_time"] = activity["start_time"].strftime("%H:%M")
    activity["created_at"] = activity["created_at"].astimezone(
        timezone.utc
    ).isoformat()
    return activity

def validate_activity(data):
    """Validate activity fields and ensure it fits within one day."""
    if not isinstance(data["title"], str) or not data["title"].strip():
        return "Title must be a non-empty string"

    start = data["start_time"]

    if isinstance(start, str):
        if not re.fullmatch(r"\d{2}:\d{2}", start):
            return "Start time must use HH:MM format"
        try:
            start = time.fromisoformat(start)
        except ValueError:
            return "Invalid start time"
    if not isinstance(start, time):
        return "Invalid start time"
    limits = {
        "duration_minutes": (5, 480),
        "max_precip_prob": (0, 100),
        "max_wind_kmh": (0, 120),
        "fallback_duration_minutes": (5, 480),
    }
    for field, (minimum, maximum) in limits.items():
        value = data[field]
        if field == "fallback_duration_minutes" and value is None:
            continue
        if type(value) is not int or not minimum <= value <= maximum:
            return f"{field} must be between {minimum} and {maximum}"
    if type(data["outdoor"]) is not bool:
        return "Outdoor must be a boolean"
    for field in ("fallback_title", "notes"):
        if data[field] is not None and not isinstance(data[field], str):
            return f"{field} must be a string or null"
    if data["lead_user_id"] is not None:
        try:
            uuid.UUID(str(data["lead_user_id"]))
        except (ValueError, TypeError):
            return "Invalid lead user ID"
    start_minutes = start.hour * 60 + start.minute
    if start_minutes + data["duration_minutes"] > 1440:
        return "Activity must finish within the event day"
    fallback_duration = data["fallback_duration_minutes"]
    if fallback_duration is not None:
        if start_minutes + fallback_duration > 1440:
            return "Fallback must finish within the event day"
    return None

def find_activity(activity_id):
    """Find an activity visible to the authenticated user."""
    try:
        uuid.UUID(activity_id)
    except ValueError:
        return None, None
    with db.get_conn("viewer", g.user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT a.*, m.role AS member_role
                FROM activities a
                JOIN event_members m ON m.event_id = a.event_id
                WHERE a.id = %s AND m.user_id = %s
                """,
                (activity_id, g.user_id),
            )
            activity = cur.fetchone()
    if activity is None:
        return None, None
    role = activity.pop("member_role")
    return activity, role

@bp.post("/events/<event_id>/activities")
@require_role("editor")
def create_activity(event_id):
    """Create an activity for an event."""
    body = request.get_json(silent=True)
    if body is None:
        return api_error(400, "bad_request", "Invalid JSON")
    if not isinstance(body, dict):
        return api_error(422, "validation_error", "Expected JSON object")
    if set(body) - set(ACTIVITY_FIELDS):
        return api_error(422, "validation_error", "Unknown activity field")
    for field in ("title", "start_time", "duration_minutes"):
        if field not in body:
            return api_error(
                422, "validation_error", f"Missing field: {field}"
            )
    data = {**DEFAULTS, **body}
    error = validate_activity(data)
    if error:
        return api_error(422, "validation_error", error)
    activity_id = uuid.uuid4()
    try:
        with db.get_conn(role_to_pool(g.role), g.user_id) as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT id FROM events WHERE id = %s FOR UPDATE",
                    (event_id,),
                )
                if cur.fetchone() is None:
                    return api_error(404, "not_found", "Event not found")
                cur.execute(
                    """
                    SELECT COUNT(*) AS total FROM activities
                    WHERE event_id = %s
                    """,
                    (event_id,),
                )
                if cur.fetchone()["total"] >= 20:
                    return api_error(
                        422, "validation_error",
                        "Maximum 20 activities per event",
                    )
                columns = ", ".join(ACTIVITY_FIELDS)
                placeholders = ", ".join(["%s"] * len(ACTIVITY_FIELDS))
                cur.execute(
                    f"""
                    INSERT INTO activities
                        (id, event_id, {columns})
                    VALUES (%s, %s, {placeholders})
                    RETURNING *
                    """,
                    (
                        activity_id,
                        event_id,
                        *(data[field] for field in ACTIVITY_FIELDS),
                    ),
                )
                activity = cur.fetchone()
    except ForeignKeyViolation:
        return api_error(
            422, "validation_error",
            "Lead must belong to the same event",
        )
    response = jsonify(serialize_activity(activity))
    response.status_code = 201
    response.headers["Location"] = f"/api/v1/activities/{activity_id}"
    return response

@bp.get("/events/<event_id>/activities")
@require_role("viewer")
def list_activities(event_id):
    """List activities belonging to an event."""
    with db.get_conn(role_to_pool(g.role), g.user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT * FROM activities
                WHERE event_id = %s
                ORDER BY start_time, id
                """,
                (event_id,),
            )
            activities = cur.fetchall()
    return jsonify([
        serialize_activity(activity) for activity in activities
    ])
@bp.get("/activities/<activity_id>")
@require_auth
def get_activity(activity_id):
    """Retrieve an individual activity."""
    activity, role = find_activity(activity_id)
    if activity is None:
        return api_error(404, "not_found", "Activity not found")
    return jsonify(serialize_activity(activity))

@bp.patch("/activities/<activity_id>")
@require_auth
def update_activity(activity_id):
    """Update an activity subject to membership permissions."""
    activity, role = find_activity(activity_id)
    if activity is None:
        return api_error(404, "not_found", "Activity not found")
    if role == "viewer":
        return api_error(403, "forbidden", "Insufficient permissions")
    if role == "lead":
        if str(activity["lead_user_id"]) != g.user_id:
            return api_error(
                403, "forbidden", "Activity is not assigned to you"
            )
    body = request.get_json(silent=True)
    if body is None:
        return api_error(400, "bad_request", "Invalid JSON")
    if not isinstance(body, dict) or not body:
        return api_error(422, "validation_error", "Expected update fields")
    if set(body) - set(ACTIVITY_FIELDS):
        return api_error(422, "validation_error", "Unknown activity field")
    if role == "lead" and set(body) - LEAD_FIELDS:
        return api_error(
            403, "forbidden", "Lead cannot edit these fields"
        )
    updated = {**activity, **body}
    error = validate_activity(updated)
    if error:
        return api_error(422, "validation_error", error)
    assignments = ", ".join(f"{field} = %s" for field in body)
    try:
        with db.get_conn(role_to_pool(role), g.user_id) as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    f"""
                    UPDATE activities SET {assignments}
                    WHERE id = %s
                    RETURNING *
                    """,
                    (*body.values(), activity_id),
                )
                result = cur.fetchone()
    except ForeignKeyViolation:
        return api_error(
            422, "validation_error",
            "Lead must belong to the same event",
        )
    if result is None:
        return api_error(403, "forbidden", "Update not permitted")
    return jsonify(serialize_activity(result))

@bp.delete("/activities/<activity_id>")
@require_auth
def delete_activity(activity_id):
    """Delete an activity as an editor or organiser."""
    activity, role = find_activity(activity_id)
    if activity is None:
        return api_error(404, "not_found", "Activity not found")
    if role not in ("editor", "organiser"):
        return api_error(403, "forbidden", "Insufficient permissions")
    with db.get_conn(role_to_pool(role), g.user_id) as conn:
        result = conn.execute(
            "DELETE FROM activities WHERE id = %s",
            (activity_id,),
        )
        if result.rowcount == 0:
            return api_error(404, "not_found", "Activity not found")
    return "", 204