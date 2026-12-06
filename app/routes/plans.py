"""Plan and plan item CRUD endpoints."""

import re
import uuid
from datetime import time, timezone

from flask import Blueprint, g, jsonify, request
from psycopg.errors import ForeignKeyViolation, UniqueViolation
from psycopg.rows import dict_row

from app import db
from app.auth import api_error, require_auth, require_role, role_to_pool

bp = Blueprint("plans", __name__, url_prefix="/api/v1")


def valid_uuid(value):
    """Check whether a value is a valid UUID."""
    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, TypeError):
        return False


def serialize(row):
    """Convert database time values into JSON-friendly values."""
    row = dict(row)

    if "start_time" in row:
        row["start_time"] = row["start_time"].strftime("%H:%M")

    if "created_at" in row:
        row["created_at"] = row["created_at"].astimezone(
            timezone.utc
        ).isoformat()

    return row


def find_plan(plan_id):
    """Find a plan and the caller's membership role."""
    if not valid_uuid(plan_id):
        return None, None

    with db.get_conn("viewer", g.user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT p.*, m.role AS member_role
                FROM plans p
                JOIN event_members m ON m.event_id = p.event_id
                WHERE p.id = %s AND m.user_id = %s
                """,
                (plan_id, g.user_id),
            )
            plan = cur.fetchone()

    if plan is None:
        return None, None

    role = plan.pop("member_role")
    return plan, role


def validate_label(body):
    """Validate a plan's label."""
    return (
        isinstance(body, dict)
        and set(body) == {"label"}
        and isinstance(body["label"], str)
        and bool(body["label"].strip())
    )


def validate_item(data, activity):
    """Validate item timing and fallback selection."""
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

    if type(data["use_fallback"]) is not bool:
        return "use_fallback must be a boolean"

    duration = activity["duration_minutes"]

    if data["use_fallback"]:
        if not activity["fallback_title"]:
            return "Activity has no fallback"

        duration = (
            activity["fallback_duration_minutes"]
            or duration
        )

    if start.hour * 60 + start.minute + duration > 1440:
        return "Plan item must finish within the event day"

    return None


@bp.post("/events/<event_id>/plans")
@require_role("editor")
def create_plan(event_id):
    """Create a named plan, with a maximum of three per event."""
    body = request.get_json(silent=True)

    if body is None:
        return api_error(400, "bad_request", "Invalid JSON")

    if not validate_label(body):
        return api_error(422, "validation_error", "Invalid label")

    plan_id = uuid.uuid4()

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
                SELECT COUNT(*) AS total
                FROM plans WHERE event_id = %s
                """,
                (event_id,),
            )

            if cur.fetchone()["total"] >= 3:
                return api_error(
                    422, "validation_error",
                    "Maximum three plans per event",
                )

            cur.execute(
                """
                INSERT INTO plans (id, event_id, label)
                VALUES (%s, %s, %s)
                RETURNING *
                """,
                (plan_id, event_id, body["label"]),
            )
            plan = cur.fetchone()

    response = jsonify(serialize(plan))
    response.status_code = 201
    response.headers["Location"] = f"/api/v1/plans/{plan_id}"
    return response


@bp.get("/events/<event_id>/plans")
@require_role("viewer")
def list_plans(event_id):
    """List all plans belonging to an event."""
    with db.get_conn(role_to_pool(g.role), g.user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT * FROM plans WHERE event_id = %s
                ORDER BY created_at, id
                """,
                (event_id,),
            )
            plans = cur.fetchall()

    return jsonify([serialize(plan) for plan in plans])


@bp.get("/plans/<plan_id>")
@require_auth
def get_plan(plan_id):
    """Retrieve a plan and its items."""
    plan, role = find_plan(plan_id)

    if plan is None:
        return api_error(404, "not_found", "Plan not found")

    with db.get_conn(role_to_pool(role), g.user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT * FROM plan_items WHERE plan_id = %s
                ORDER BY start_time, id
                """,
                (plan_id,),
            )
            items = cur.fetchall()

    result = serialize(plan)
    result["items"] = [serialize(item) for item in items]

    return jsonify(result)


@bp.patch("/plans/<plan_id>")
@require_auth
def update_plan(plan_id):
    """Change a plan's label."""
    plan, role = find_plan(plan_id)

    if plan is None:
        return api_error(404, "not_found", "Plan not found")

    if role not in ("editor", "organiser"):
        return api_error(403, "forbidden", "Insufficient permissions")

    body = request.get_json(silent=True)

    if body is None:
        return api_error(400, "bad_request", "Invalid JSON")

    if not validate_label(body):
        return api_error(422, "validation_error", "Invalid label")

    with db.get_conn(role_to_pool(role), g.user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                UPDATE plans SET label = %s
                WHERE id = %s RETURNING *
                """,
                (body["label"], plan_id),
            )
            result = cur.fetchone()

    if result is None:
        return api_error(404, "not_found", "Plan not found")

    return jsonify(serialize(result))


@bp.delete("/plans/<plan_id>")
@require_auth
def delete_plan(plan_id):
    """Delete a plan unless it has a recorded decision."""
    plan, role = find_plan(plan_id)

    if plan is None:
        return api_error(404, "not_found", "Plan not found")

    if role not in ("editor", "organiser"):
        return api_error(403, "forbidden", "Insufficient permissions")

    try:
        with db.get_conn(role_to_pool(role), g.user_id) as conn:
            result = conn.execute(
                "DELETE FROM plans WHERE id = %s",
                (plan_id,),
            )

            if result.rowcount == 0:
                return api_error(404, "not_found", "Plan not found")

    except ForeignKeyViolation:
        return api_error(
            409, "conflict", "Plan has a recorded decision"
        )

    return "", 204


@bp.post("/plans/<plan_id>/items")
@require_auth
def create_plan_item(plan_id):
    """Add an existing event activity to a plan."""
    plan, role = find_plan(plan_id)

    if plan is None:
        return api_error(404, "not_found", "Plan not found")

    if role not in ("editor", "organiser"):
        return api_error(403, "forbidden", "Insufficient permissions")

    body = request.get_json(silent=True)

    if body is None:
        return api_error(400, "bad_request", "Invalid JSON")

    if not isinstance(body, dict):
        return api_error(422, "validation_error", "Expected JSON object")

    allowed = {"activity_id", "start_time", "use_fallback"}

    if set(body) - allowed:
        return api_error(422, "validation_error", "Unknown item field")

    if not {"activity_id", "start_time"} <= set(body):
        return api_error(422, "validation_error", "Missing item fields")

    if not valid_uuid(body["activity_id"]):
        return api_error(422, "validation_error", "Invalid activity ID")

    data = {"use_fallback": False, **body}
    item_id = uuid.uuid4()

    try:
        with db.get_conn(role_to_pool(role), g.user_id) as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT * FROM activities
                    WHERE id = %s AND event_id = %s
                    """,
                    (data["activity_id"], plan["event_id"]),
                )
                activity = cur.fetchone()

                if activity is None:
                    return api_error(
                        422, "validation_error",
                        "Activity must belong to the same event",
                    )

                error = validate_item(data, activity)

                if error:
                    return api_error(422, "validation_error", error)

                cur.execute(
                    """
                    INSERT INTO plan_items
                        (id, plan_id, event_id, activity_id,
                         start_time, use_fallback)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        item_id,
                        plan_id,
                        plan["event_id"],
                        data["activity_id"],
                        data["start_time"],
                        data["use_fallback"],
                    ),
                )
                item = cur.fetchone()

    except UniqueViolation:
        return api_error(
            409, "conflict", "Activity already in this plan"
        )

    except ForeignKeyViolation:
        return api_error(
            422, "validation_error", "Invalid plan or activity"
        )

    response = jsonify(serialize(item))
    response.status_code = 201
    response.headers["Location"] = (
        f"/api/v1/plans/{plan_id}/items/{item_id}"
    )
    return response


@bp.patch("/plans/<plan_id>/items/<item_id>")
@require_auth
def update_plan_item(plan_id, item_id):
    """Change an item's start time or fallback selection."""
    plan, role = find_plan(plan_id)

    if plan is None or not valid_uuid(item_id):
        return api_error(404, "not_found", "Plan or item not found")

    if role not in ("editor", "organiser"):
        return api_error(403, "forbidden", "Insufficient permissions")

    body = request.get_json(silent=True)

    if body is None:
        return api_error(400, "bad_request", "Invalid JSON")

    if not isinstance(body, dict) or not body:
        return api_error(422, "validation_error", "Expected update fields")

    if set(body) - {"start_time", "use_fallback"}:
        return api_error(422, "validation_error", "Unknown item field")

    with db.get_conn(role_to_pool(role), g.user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT * FROM plan_items
                WHERE id = %s AND plan_id = %s
                """,
                (item_id, plan_id),
            )
            item = cur.fetchone()

            if item is None:
                return api_error(404, "not_found", "Item not found")

            cur.execute(
                "SELECT * FROM activities WHERE id = %s",
                (item["activity_id"],),
            )
            activity = cur.fetchone()

            if activity is None:
                return api_error(404, "not_found", "Activity not found")

            updated = {**item, **body}
            error = validate_item(updated, activity)

            if error:
                return api_error(422, "validation_error", error)

            cur.execute(
                """
                UPDATE plan_items
                SET start_time = %s, use_fallback = %s
                WHERE id = %s AND plan_id = %s
                RETURNING *
                """,
                (
                    updated["start_time"],
                    updated["use_fallback"],
                    item_id,
                    plan_id,
                ),
            )
            result = cur.fetchone()

    if result is None:
        return api_error(404, "not_found", "Item not found")

    return jsonify(serialize(result))


@bp.delete("/plans/<plan_id>/items/<item_id>")
@require_auth
def delete_plan_item(plan_id, item_id):
    """Remove an activity from a plan."""
    plan, role = find_plan(plan_id)

    if plan is None or not valid_uuid(item_id):
        return api_error(404, "not_found", "Plan or item not found")

    if role not in ("editor", "organiser"):
        return api_error(403, "forbidden", "Insufficient permissions")

    with db.get_conn(role_to_pool(role), g.user_id) as conn:
        result = conn.execute(
            """
            DELETE FROM plan_items
            WHERE id = %s AND plan_id = %s
            """,
            (item_id, plan_id),
        )

        if result.rowcount == 0:
            return api_error(404, "not_found", "Item not found")

    return "", 204