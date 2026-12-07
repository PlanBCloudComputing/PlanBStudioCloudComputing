"""Create demo data or load-test data through the public API.

Purpose:
  python scripts/seed.py demo       five demo people and one event for the video
  python scripts/seed.py loadtest   load-test users, each with an event for loadtest/locustfile.py

Important logic:
  * Everything goes through the REST API, so the same validation and database roles apply
    as for a real user. Nothing connects to the database directly.
  * The password for these made-up accounts is never stored in git. It is read from
    PLANB_SEED_PASSWORD, or else generated once and kept in local/seed_password.txt.
  * Safe to run again: existing accounts and events are reused, and each event gets a
    fresh weather snapshot. This calls the real weather service once per event, which is
    why seeding is separate from the load test.
"""
import argparse
import datetime
import os
import pathlib
import secrets
import sys

import requests

DEFAULT_URL = "https://planb-api-127426028241.europe-west2.run.app"
PASSWORD_FILE = pathlib.Path(__file__).resolve().parent.parent / "local" / "seed_password.txt"


def seed_password():
    """Return the shared password for seeded accounts, creating it on first use."""
    if os.environ.get("PLANB_SEED_PASSWORD"):
        return os.environ["PLANB_SEED_PASSWORD"]
    if not PASSWORD_FILE.exists():
        PASSWORD_FILE.parent.mkdir(exist_ok=True)
        PASSWORD_FILE.write_text(secrets.token_urlsafe(12), encoding="utf-8")
    return PASSWORD_FILE.read_text(encoding="utf-8").strip()


class Api:
    """A tiny client for one logged-in person."""

    def __init__(self, base, email, name):
        """Register the account if needed, then log in."""
        self.base = base.rstrip("/") + "/api/v1"
        self.session = requests.Session()
        password = seed_password()
        self.call("POST", "/auth/register", ok=(201, 409),
                  json={"email": email, "display_name": name, "password": password})
        token = self.call("POST", "/auth/login", json={"email": email, "password": password})["access_token"]
        self.session.headers["Authorization"] = "Bearer " + token

    def call(self, method, path, ok=(200, 201), **kwargs):
        """Send one request and return the JSON body; stop the script on an unexpected status."""
        response = self.session.request(method, self.base + path, timeout=60, **kwargs)
        if response.status_code not in ok:
            sys.exit("%s %s -> %s %s" % (method, path, response.status_code, response.text[:200]))
        return response.json() if response.content else None


def get_or_create_event(owner, title, activities, plans):
    """Return the id of the owner's event with this title, building it if it is missing.

    activities: list of activity bodies. plans: list of (label, shift_hours, use_fallback_for).
    """
    for event in owner.call("GET", "/events?limit=100"):
        if event["title"] == title:
            return event["id"]
    event_date = (datetime.date.today() + datetime.timedelta(days=5)).isoformat()
    event_id = owner.call("POST", "/events", json={
        "title": title, "event_date": event_date, "timezone": "Europe/London",
        "venue_name": "Mile End Park, London", "venue_lat": 51.5231, "venue_lon": -0.0367})["id"]
    created = [owner.call("POST", "/events/%s/activities" % event_id, json=body) for body in activities]
    for label, shift, fallback_for in plans:
        plan_id = owner.call("POST", "/events/%s/plans" % event_id, json={"label": label})["id"]
        for index, activity in enumerate(created):
            hour, minute = activities[index]["start_time"].split(":")
            owner.call("POST", "/plans/%s/items" % plan_id, json={
                "activity_id": activity["id"],
                "start_time": "%02d:%s" % (int(hour) + shift, minute),
                "use_fallback": index in fallback_for})
    return event_id


def activity(title, start, minutes, rain, wind, fallback, outdoor=True):
    """Build one activity request body."""
    return {"title": title, "start_time": start, "duration_minutes": minutes, "outdoor": outdoor,
            "max_precip_prob": rain, "max_wind_kmh": wind,
            "fallback_title": fallback, "fallback_duration_minutes": minutes}


def seed_demo(base):
    """Create alice, bob, cara, dan (members) and eve (outsider) with one picnic event."""
    people = {name: Api(base, name + "@example.com", name.title()) for name in ("alice", "bob", "cara", "dan", "eve")}
    alice = people["alice"]
    activities = [
        activity("Welcome and setup", "09:00", 60, 60, 35, "Setup in the hall"),
        activity("Rounders", "10:00", 90, 30, 30, "Board games"),
        activity("Treasure hunt", "11:30", 60, 40, 35, "Indoor quiz"),
        activity("Picnic lunch", "12:30", 60, 20, 25, "Lunch in the common room"),
        activity("Frisbee", "13:30", 60, 30, 20, "Table tennis"),
        activity("Craft stall", "14:30", 60, 25, 15, "Craft tables indoors"),
        activity("Tug of war", "15:30", 30, 50, 40, "Charades"),
        activity("Closing photos", "16:00", 30, 40, 40, "Photos in the lobby"),
    ]
    plans = [("Original", 0, set()), ("One hour later", 1, set()), ("Wet weather", 0, {1, 3, 5})]
    event_id = get_or_create_event(alice, "Society Summer Picnic", activities, plans)

    for name, role in (("bob", "editor"), ("cara", "lead"), ("dan", "viewer")):
        alice.call("POST", "/events/%s/members" % event_id, ok=(201, 409),
                   json={"email": name + "@example.com", "role": role})
    # Cara leads Rounders only, so the demo can show a lead editing their own activity.
    cara_id = people["cara"].call("GET", "/users/me")["id"]
    for item in alice.call("GET", "/events/%s/activities" % event_id):
        if item["title"] == "Rounders":
            alice.call("PATCH", "/activities/%s" % item["id"], json={"lead_user_id": cara_id})
    alice.call("POST", "/events/%s/weather/refresh" % event_id)

    print("Demo event id:", event_id)
    print("People: alice (organiser), bob (editor), cara (lead), dan (viewer), eve (outsider) @example.com")


def seed_loadtest(base, users):
    """Create the load-test accounts, each owning an event with 20 activities and 3 plans."""
    activities = [activity("Activity %02d" % i, "%02d:00" % (8 + i % 12), 60, 50, 30, "Indoor option")
                  for i in range(20)]
    plans = [("Original", 0, set()), ("Later", 1, set()), ("Wet weather", 0, set(range(0, 20, 2)))]
    for number in range(users):
        owner = Api(base, "loadtest%d@example.com" % number, "Load Test %d" % number)
        event_id = get_or_create_event(owner, "Load test event", activities, plans)
        owner.call("POST", "/events/%s/weather/refresh" % event_id)
        print("loadtest%d ready" % number)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("what", choices=("demo", "loadtest"))
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--users", type=int, default=10, help="number of load-test accounts")
    args = parser.parse_args()
    if args.what == "demo":
        seed_demo(args.url)
    else:
        seed_loadtest(args.url, args.users)
    print("Password: see PLANB_SEED_PASSWORD or local/seed_password.txt")
