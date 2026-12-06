# Forecast stress test (owner: Katie)

**One sentence explanation:**

We test how robust each event plan is by creating multiple slightly altered versions of a saved weather forecast and calculating the percentage of simulations in which all activities remain within their weather tolerances.

## 1. What is perturbed

The precipitation probability, wind speed and timing of the saved weather forecast are randomly adjusted. Temperature remains unchanged in the initial version. Changing the timing allows us to account for weather conditions arriving earlier or later than originally forecast.

## 2. How much

Precipitation probability: add a normally distributed random value with a mean of 0 and a standard deviation of 15 percentage points. Restrict the resulting probability to between 0% and 100%.

Wind speed: multiply the original wind speed by a normally distributed random value with a mean of 1 and a standard deviation of 0.2. Restrict wind speeds to non negative values.

Timing: randomly shift the precipitation probability and wind speed by -2, -1, 0, 1 or 2 hours, with each option equally likely. Use the nearest available forecast value at the boundaries.

These parameters are modelling assumptions rather than calibrated estimates of weather forecast uncertainty.

## 3. Reproducibility

Each saved comparison stores the random seed, forecast snapshot ID, number of simulations and method version (v1).

All selected plans are tested against the same forecast variations to ensure a fair comparison.

Using the same inputs, unchanged activity and plan definitions, and implementation allows the results to be reproduced.

## 4. Output

The comparison endpoint returns the proportion of simulations in which all scheduled activities remain within their weather tolerances for each plan. The frontend displays this proportion as a percentage.

The comparison also reports:

- Exposure minutes under the original saved forecast.
- The proportion of simulations in which each activity fails.
- The weakest activity based on how frequently it exceeds its tolerances, where failures occur.

Indoor activities and selected indoor fallbacks are treated as unaffected by outdoor weather tolerances.

The results represent robustness under the chosen simulation assumptions rather than a probability of real world success.

## 5. Cost and scaling

Users can select 500, 2,000 or 5,000 forecast variations through the frontend. The API supports between 100 and 5,000 simulations.

Each variation requires generating modified weather conditions and checking the tolerances of scheduled activities.

The deployment script configures Cloud Run with 1 vCPU, 512 MiB of memory and a request concurrency of 4.

The planned scaling experiment compares a maximum of one instance against a maximum of three instances under an equivalent workload.

Increasing the number of simultaneous requests allows us to investigate autoscaling under genuine computational demand. No artificial delays or unnecessary loops are used.

Cloud performance and scaling results require experimental verification.

See [SCALING_PLAYBOOK.md](SCALING_PLAYBOOK.md) for the experiment procedure.

## 6. Tests

The engine has been tested using small examples with known expected results.

- If a maximum wind tolerance is 30 km/h and the simulated wind speeds are 20, 30, 35 and 25 km/h, the expected robustness score is 75%.
- If all simulations exceed an activity's tolerance, the expected score is 0%.
- If all activities remain within their tolerances in every simulation, the expected score is 100%.
- Repeating a comparison with identical inputs and the same random seed produces identical results.
- Perturbed precipitation probabilities and wind speeds remain within their permitted bounds.
- Indoor activities and selected indoor fallbacks are unaffected by outdoor weather tolerances.
- Exposure minutes are calculated against scheduled activity times.

All seven stress test unit tests passed during local testing.

On 6 December 2026, the full local automated test suite passed all 102 tests.

## 7. Limitations

The initial implementation assumes a regular hourly forecast. Irregular forecast hours, including daylight saving transitions, require additional validation.

Historical comparisons store their results and simulation parameters, but reproducing them requires unchanged activity and plan definitions.