"""Load test for the scaling experiment (docs/SCALING_PLAYBOOK.md).

Purpose: put the same realistic load on the service twice (max 1 instance, then max 3) and
show how requests are shared between Cloud Run instances.

Run (after `python scripts/seed.py loadtest`; needs `pip install locust`):
  locust -f loadtest/locustfile.py --headless -u 40 -r 4 -t 4m \
      --host https://planb-api-127426028241.europe-west2.run.app --csv results/run_a_max1

Important logic:
  * Each simulated user logs in once as one of the seeded accounts and works on its event.
  * The comparison request is the real CPU work (the forecast stress test). It uses the
    forecast already saved in the database, so the weather service is never called here.
  * Every response carries X-Served-By (the instance id). We count them and print the
    table when the test ends: that is the evidence of load balancing.
"""
import collections
import itertools
import os
import pathlib
import random

from locust import HttpUser, between, events, task

ACCOUNTS = int(os.environ.get("PLANB_LOAD_ACCOUNTS", "10"))
PASSWORD_FILE = pathlib.Path(__file__).resolve().parent.parent / "local" / "seed_password.txt"

served_by = collections.Counter()
account_numbers = itertools.count()


def seed_password():
    """The password used by scripts/seed.py (environment variable or the local file)."""
    return os.environ.get("PLANB_SEED_PASSWORD") or PASSWORD_FILE.read_text(encoding="utf-8").strip()


class Organiser(HttpUser):
    """One organiser browsing plans and running stress tests."""

    wait_time = between(0.5, 1.5)

    def on_start(self):
        """Log in and look up this account's event, plans and activities once."""
        email = "loadtest%d@example.com" % (next(account_numbers) % ACCOUNTS)
        login = self.call("POST", "/api/v1/auth/login", "login",
                          json={"email": email, "password": seed_password()})
        self.client.headers["Authorization"] = "Bearer " + login.json()["access_token"]
        self.event_id = self.call("GET", "/api/v1/events", "list events").json()[0]["id"]
        self.plan_ids = [p["id"] for p in self.call(
            "GET", "/api/v1/events/%s/plans" % self.event_id, "list plans").json()]
        self.activity_ids = [a["id"] for a in self.call(
            "GET", "/api/v1/events/%s/activities" % self.event_id, "list activities").json()]

    def call(self, method, path, name, **kwargs):
        """Send a request, group it under `name` in the report and count the instance that answered."""
        response = self.client.request(method, path, name=name, **kwargs)
        # No header means Cloud Run turned the request away before it reached an instance (429).
        instance = response.headers.get("X-Served-By")
        if instance and instance not in served_by:
            # Printed the first time a container answers, so new containers show up live.
            seen = 1 + sum(1 for key in served_by if not key.startswith("rejected"))
            print(">>> new container serving requests: %s (%d so far)" % (instance, seen), flush=True)
        served_by[instance or "rejected (%s)" % response.status_code] += 1
        return response

    @task(3)
    def list_plans(self):
        """Browse: list the plans of this user's event."""
        self.call("GET", "/api/v1/events/%s/plans" % self.event_id, "list plans")

    @task(3)
    def read_plan(self):
        """Browse: open one plan and its items."""
        self.call("GET", "/api/v1/plans/%s" % random.choice(self.plan_ids), "read plan")

    @task(4)
    def compare(self):
        """The CPU-heavy request: stress-test all three plans against 500 altered forecasts."""
        self.call("POST", "/api/v1/events/%s/comparisons" % self.event_id, "compare (500 runs)",
                  json={"plan_ids": self.plan_ids, "runs": 500})

    @task(1)
    def edit_activity(self):
        """A small write, so the database is updated during the test too."""
        self.call("PATCH", "/api/v1/activities/%s" % random.choice(self.activity_ids), "edit activity",
                  json={"notes": "load test"})


@events.test_stop.add_listener
def print_instance_table(**_):
    """Print how many requests each instance served."""
    total = sum(served_by.values()) or 1
    print("\nRequests served per instance (X-Served-By)")
    for instance, count in served_by.most_common():
        print("  %-12s %6d  %5.1f%%" % (instance, count, 100.0 * count / total))
