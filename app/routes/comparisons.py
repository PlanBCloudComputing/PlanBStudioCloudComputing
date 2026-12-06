"""Endpoints for running and retrieving forecast comparisons."""

import secrets
import uuid
from datetime import timezone

from flask import Blueprint, g, jsonify, request
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app import db, stress
from app.auth import api_error, require_auth, require_role, role_to_pool

bp = Blueprint("comparisons", __name__, url_prefix="/api/v1")


def valid_uuid(value):
    """Check whether a value is a valid UUID."""
    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, TypeError):
        return False


def serialize_comparison(comparison):
    """Convert a saved comparison into a JSON response."""
    result = dict(comparison)

    result["created_at"] = result["created_at"].astimezone(
        timezone.utc
    ).isoformat()

    return result


@bp.post("/events/<event_id>/comparisons")
@require_role("editor")
def create_comparison(event_id):
    """Run and save a seeded forecast stress test."""

    body = request.get_json(silent=True)

    if body is None:
        return api_error(400, "bad_request", "Invalid JSON")

    if not isinstance(body, dict):
        return api_error(
            422, "validation_error", "Expected JSON object"
        )

    allowed = {"plan_ids", "runs", "seed", "snapshot_id"}

    if set(body) - allowed:
        return api_error(
            422, "validation_error", "Unknown comparison field"
        )

    plan_ids = body.get("plan_ids")
    runs = body.get("runs", 500)
    seed = body.get("seed", secrets.randbits(31))
    snapshot_id = body.get("snapshot_id")

    if not isinstance(plan_ids, list) or not 1 <= len(plan_ids) <= 3:
        return api_error(
            422, "validation_error",
            "Select between one and three plans",
        )

    if not all(valid_uuid(value) for value in plan_ids):
        return api_error(
            422, "validation_error", "Invalid plan ID"
        )

    plan_ids = [str(uuid.UUID(str(value))) for value in plan_ids]

    if len(set(plan_ids)) != len(plan_ids):
        return api_error(
            422, "validation_error", "Duplicate plan IDs"
        )

    if type(runs) is not int or not 100 <= runs <= 5000:
        return api_error(
            422, "validation_error",
            "Runs must be between 100 and 5000",
        )

    if type(seed) is not int or not -(2**63) <= seed < 2**63:
        return api_error(
            422, "validation_error", "Invalid random seed"
        )

    if snapshot_id is not None and not valid_uuid(snapshot_id):
        return api_error(
            422, "validation_error", "Invalid snapshot ID"
        )

    with db.get_conn(role_to_pool(g.role), g.user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:

            if snapshot_id is None:
                cur.execute(
                    """
                    SELECT * FROM weather_snapshots
                    WHERE event_id = %s
                    ORDER BY fetched_at DESC, id DESC
                    LIMIT 1
                    """,
                    (event_id,),
                )

            else:
                cur.execute(
                    """
                    SELECT * FROM weather_snapshots
                    WHERE event_id = %s AND id = %s
                    """,
                    (event_id, snapshot_id),
                )

            snapshot = cur.fetchone()

            if snapshot is None:
                if snapshot_id is not None:
                    return api_error(
                        422, "validation_error",
                        "Invalid weather snapshot",
                    )

                return api_error(
                    409, "conflict",
                    "Fetch a weather forecast first",
                )

            cur.execute(
                """
                SELECT * FROM activities
                WHERE event_id = %s
                ORDER BY id
                """,
                (event_id,),
            )

            activities = cur.fetchall()
            plans = []

            for plan_id in plan_ids:
                cur.execute(
                    """
                    SELECT * FROM plans
                    WHERE id = %s AND event_id = %s
                    """,
                    (plan_id, event_id),
                )

                plan = cur.fetchone()

                if plan is None:
                    return api_error(
                        422, "validation_error",
                        "All plans must belong to the same event",
                    )

                cur.execute(
                    """
                    SELECT * FROM plan_items
                    WHERE plan_id = %s AND event_id = %s
                    ORDER BY start_time, id
                    """,
                    (plan_id, event_id),
                )

                plan["items"] = cur.fetchall()

                if not plan["items"]:
                    return api_error(
                        422, "validation_error",
                        "Cannot compare an empty plan",
                    )

                plans.append(plan)

    # Run the simulations outside the database connection.
    try:
        results = stress.run_comparison(
            activities,
            plans,
            snapshot["hourly"],
            runs,
            seed,
        )

    except (ValueError, KeyError, TypeError):
        return api_error(
            422, "validation_error",
            "Forecast or plan data cannot be compared",
        )

    comparison_id = uuid.uuid4()

    with db.get_conn(role_to_pool(g.role), g.user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                INSERT INTO comparisons
                    (id, event_id, snapshot_id, method_version,
                     seed, runs, results, created_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING *
                """,
                (
                    comparison_id,
                    event_id,
                    snapshot["id"],
                    stress.METHOD_VERSION,
                    seed,
                    runs,
                    Jsonb(results),
                    g.user_id,
                ),
            )

            comparison = cur.fetchone()

    response = jsonify(serialize_comparison(comparison))
    response.status_code = 201

    response.headers["Location"] = (
        f"/api/v1/comparisons/{comparison_id}"
    )

    return response


@bp.get("/events/<event_id>/comparisons")
@require_role("viewer")
def list_comparisons(event_id):
    """List saved comparisons belonging to an event."""

    with db.get_conn(role_to_pool(g.role), g.user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT * FROM comparisons
                WHERE event_id = %s
                ORDER BY created_at DESC, id DESC
                """,
                (event_id,),
            )

            comparisons = cur.fetchall()

    return jsonify([
        serialize_comparison(comparison)
        for comparison in comparisons
    ])


@bp.get("/comparisons/<comparison_id>")
@require_auth
def get_comparison(comparison_id):
    """Retrieve a saved comparison visible to the caller."""

    if not valid_uuid(comparison_id):
        return api_error(
            404, "not_found", "Comparison not found"
        )

    with db.get_conn("viewer", g.user_id) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT c.*
                FROM comparisons c
                JOIN event_members m
                    ON m.event_id = c.event_id
                WHERE c.id = %s AND m.user_id = %s
                """,
                (comparison_id, g.user_id),
            )

            comparison = cur.fetchone()

    if comparison is None:
        return api_error(
            404, "not_found", "Comparison not found"
        )

    return jsonify(serialize_comparison(comparison))