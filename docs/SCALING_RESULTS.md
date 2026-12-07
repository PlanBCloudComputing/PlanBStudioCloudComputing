# Scaling results (see SCALING_PLAYBOOK.md for the method)

Run on 7 December 2026 against the live Cloud Run service (europe-west2), from one laptop.

Same load both times: `loadtest/locustfile.py`, 40 users, 4 users started per second, 4 minutes,
concurrency 4, 1 vCPU and 512 MiB per instance. Only the instance limit changed.

| | Run A: max 1 instance | Run B: max 3 instances |
|---|---|---|
| Requests sent | 2,962 | 1,978 |
| Successful requests | 720 | 1,912 |
| Successful per second (over 240 s) | about 3.0 | about 8.0 |
| Rejected with 429 | 2,242 (76%) | 66 (3%) |
| Successful stress-test comparisons | 189 | 620 |
| p95 response time, all requests | 10 s | 8.4 s |
| Requests by instance | one instance served every success | 658 / 627 / 627 |

## What this shows

* With one instance allowed, the service cannot take the load: Cloud Run turns away the requests
  that do not fit within the concurrency limit (429 Too Many Requests).
* With up to three instances, about 2.7 times as many requests succeed each second, and they are
  shared almost evenly between the three instance ids (the `X-Served-By` response header).
* The work that fills an instance is the forecast stress test, which is CPU-bound.

## Reading the numbers honestly

* Run A sends more requests only because a rejection returns at once, so each simulated user sends
  its next request sooner. For the same reason Run A's median response time (17 ms) is meaningless
  and is left out of the table.
* Run B still rejected 3% of requests, so three instances is close to the limit for this load.
* The test ran once per setting. Numbers will vary between runs.

Raw figures: `docs/scaling/run_a_max1_stats.csv` and `docs/scaling/run_b_max3_stats.csv`.
