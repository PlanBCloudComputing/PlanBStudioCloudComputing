from test_events import client, make_user, event_data
from test_activities import activity_data


def test_plan_lifecycle(client):
    """Test creating, reading, updating and deleting plans and items."""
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
        response = client.post(
            event_url + "/activities",
            json=activity_data(),
            headers=headers,
        )
        assert response.status_code == 201
        activity_id = response.json["id"]

        response = client.post(
            event_url + "/plans",
            json={"label": "Plan A"},
            headers=headers,
        )
        assert response.status_code == 201

        plan_id = response.json["id"]
        plan_url = f"/api/v1/plans/{plan_id}"

        response = client.get(
            event_url + "/plans", headers=headers
        )
        assert response.status_code == 200
        assert len(response.json) == 1

        response = client.patch(
            plan_url,
            json={"label": "Original Plan"},
            headers=headers,
        )
        assert response.status_code == 200
        assert response.json["label"] == "Original Plan"

        item_data = {
            "activity_id": activity_id,
            "start_time": "13:00",
            "use_fallback": False,
        }

        response = client.post(
            plan_url + "/items",
            json=item_data,
            headers=headers,
        )
        assert response.status_code == 201

        item_id = response.json["id"]
        item_url = f"{plan_url}/items/{item_id}"

        response = client.get(plan_url, headers=headers)
        assert response.status_code == 200
        assert len(response.json["items"]) == 1

        response = client.patch(
            item_url,
            json={"use_fallback": True},
            headers=headers,
        )
        assert response.status_code == 200
        assert response.json["use_fallback"] is True

        response = client.post(
            plan_url + "/items",
            json=item_data,
            headers=headers,
        )
        assert response.status_code == 409

        response = client.delete(item_url, headers=headers)
        assert response.status_code == 204

        response = client.delete(plan_url, headers=headers)
        assert response.status_code == 204

        response = client.get(plan_url, headers=headers)
        assert response.status_code == 404

    finally:
        client.delete(event_url, headers=headers)


def test_plan_limit(client):
    """Reject attempts to create more than three plans."""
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
        for i in range(3):
            response = client.post(
                event_url + "/plans",
                json={"label": f"Plan {i + 1}"},
                headers=headers,
            )
            assert response.status_code == 201

        response = client.post(
            event_url + "/plans",
            json={"label": "Plan 4"},
            headers=headers,
        )
        assert response.status_code == 422

    finally:
        client.delete(event_url, headers=headers)


def test_plan_nonmember(client):
    """Prevent outsiders from accessing plans."""
    owner = make_user(client)
    outsider = make_user(client)

    response = client.post(
        "/api/v1/events",
        json=event_data(),
        headers=owner,
    )
    assert response.status_code == 201

    event_id = response.json["id"]
    event_url = f"/api/v1/events/{event_id}"

    try:
        response = client.post(
            event_url + "/plans",
            json={"label": "Plan A"},
            headers=owner,
        )
        assert response.status_code == 201

        plan_id = response.json["id"]
        plan_url = f"/api/v1/plans/{plan_id}"

        response = client.get(plan_url, headers=outsider)
        assert response.status_code == 404

        response = client.patch(
            plan_url,
            json={"label": "Changed"},
            headers=outsider,
        )
        assert response.status_code == 404

        response = client.delete(plan_url, headers=outsider)
        assert response.status_code == 404

    finally:
        client.delete(event_url, headers=owner)