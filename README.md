# Plan B Studio

ECS781P Cloud Computing mini-project, Queen Mary University of London (2026-27).

Team: Alvi Hossain, Katie, Steven.

## 1. Project overview

Plan B Studio is a cloud based application that helps event organisers plan outdoor events and prepare alternatives for unsuitable weather conditions.

Users can create events, schedule activities, define weather tolerances and create alternative plans with indoor fallbacks. The application retrieves real weather forecasts from Open-Meteo and stores forecast snapshots in a PostgreSQL database.

A forecast stress test compares alternative plans against multiple randomly altered versions of the same forecast. This allows organisers to assess the robustness of each plan before recording their final decision.

## 2. Main functionality

- User registration and authentication.
- Event creation and management.
- Event membership and role based permissions.
- Activity scheduling and weather tolerance settings.
- Indoor fallback activities.
- Live weather retrieval and cached forecast snapshots.
- Creation of up to three alternative plans per event.
- Reproducible forecast stress testing.
- Visual comparison of plan robustness.
- Saved comparison history.
- Permanent decision logging.
- Health and readiness endpoints.

## 3. Architecture

The application uses a containerised Flask REST API with a browser-based frontend and a PostgreSQL database.

```mermaid
flowchart TD
    A[User browser] --> B[Cloud Run HTTPS endpoint]
    B --> C[Cloud Run load balancing]
    C --> D[Flask container instance 1]
    C --> E[Flask container instance 2]
    C --> F[Flask container instance 3]
    D --> G[Cloud SQL PostgreSQL]
    E --> G
    F --> G
    D --> H[Open-Meteo API]
    E --> H
    F --> H
    I[Secret Manager] --> D
    I --> E
    I --> F
```

The diagram represents the intended cloud deployment architecture. Cloud Run can increase or decrease the number of application instances according to demand.

Application instances are stateless. Persistent information is stored in Cloud SQL, allowing requests to be handled by different instances without losing event data or saved comparisons.

Authentication uses JSON Web Tokens rather than server side sessions.

## 4. Technology stack

| Technology | Purpose |
|---|---|
| Python 3.12 | Backend application and stress test calculations |
| Flask | REST API and static frontend delivery |
| Gunicorn | Production WSGI server |
| HTML, CSS and JavaScript | Browser based user interface |
| Docker | Application containerisation and local database |
| PostgreSQL 16 | Relational data storage |
| Psycopg | PostgreSQL connectivity and connection pooling |
| Google Cloud Run | Managed container hosting and autoscaling |
| Google Cloud SQL | Managed PostgreSQL database |
| Google Secret Manager | Secure storage of production credentials |
| Open-Meteo | External weather forecast provider |
| Requests | External HTTP requests |
| PyJWT | JSON Web Token authentication |
| Argon2 | Password hashing |
| pytest | Automated testing |
| Locust | Cloud load testing |

## 5. Repository layout

| Path | Purpose |
|---|---|
| `app/` | Flask application and backend modules |
| `app/routes/` | REST API endpoint implementations |
| `app/static/` | HTML, CSS and JavaScript frontend |
| `app/weather.py` | Open-Meteo weather adapter |
| `app/stress.py` | Forecast perturbation and robustness calculations |
| `app/auth.py` | Authentication and authorisation helpers |
| `app/db.py` | Database connections and role specific pools |
| `app/config.py` | Environment based configuration |
| `db/migrations/` | Database roles, schema and security policies |
| `tests/` | Automated unit and integration tests |
| `scripts/deploy.sh` | Cloud Run deployment script |
| `Dockerfile` | Production application container |
| `docker-compose.yml` | Local PostgreSQL development environment |
| `requirements.txt` | Python dependencies |
| `PLAN.md` | Project plan, ownership and risks |
| `docs/PHASES.md` | Detailed tasks and implementation phases |
| `docs/API_SPEC.md` | REST API contract |
| `docs/ROLE_DESIGN.md` | Database roles and security design |
| `docs/STRESS_TEST.md` | Forecast stress test methodology |
| `docs/SCALING_PLAYBOOK.md` | Cloud scaling experiment procedure |
| `docs/VIDEO_SCRIPT.md` | Demonstration recording plan |
| `docs/WEATHER_FAILURE_DEMO.md` | Weather provider failure demonstration |
| `docs/samples/` | Example weather API response |
| `.githooks/commit-msg` | Single author commit convention check |
| `scripts/check-authors.sh` | Pre submission authorship check |

## 6. Local installation and setup

### Prerequisites

- Git
- Python 3.12
- Docker with Docker Compose
- Internet access for installing dependencies and retrieving live weather

### Clone the repository

```bash
git clone https://github.com/PlanBCloudComputing/PlanBStudioCloudComputing.git
cd PlanBStudioCloudComputing
```

Team members should configure their Git identity and repository hooks:

```bash
git config user.name "Your Name"
git config user.email "Your verified GitHub email"
git config core.hooksPath .githooks
```

### Start PostgreSQL

```bash
docker compose up -d
docker compose ps -a
```

The database service should become healthy, and the password configuration service should complete successfully.

The local database uses host port 5433 to avoid conflicts with other PostgreSQL installations.

Database migrations are applied automatically when the database volume is first created.

### Windows PowerShell setup

Create a virtual environment and install the dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Configure the local environment:

```powershell
$env:DB_HOST = "localhost"
$env:DB_PORT = "5433"
$env:DB_NAME = "planb"
$env:DB_PASSWORDS_JSON = '{"auth":"local_dev_only","viewer":"local_dev_only","lead":"local_dev_only","editor":"local_dev_only","organiser":"local_dev_only","weather_ingest":"local_dev_only"}'
$env:JWT_SECRET = "local-development-testing-secret-only"
```

Start the application:

```powershell
.\.venv\Scripts\python.exe -m flask --app app:create_app run
```

### Linux or macOS setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Configure the local environment:

```bash
export DB_HOST=localhost
export DB_PORT=5433
export DB_NAME=planb
export DB_PASSWORDS_JSON='{"auth":"local_dev_only","viewer":"local_dev_only","lead":"local_dev_only","editor":"local_dev_only","organiser":"local_dev_only","weather_ingest":"local_dev_only"}'
export JWT_SECRET="local-development-testing-secret-only"
```

Start the application:

```bash
python -m flask --app app:create_app run
```

### Open the application

Navigate to:

http://127.0.0.1:5000/

Register an account and log in to access the event planning workspace.

The credentials above are intended only for local development. Production credentials must be stored securely and must never be committed to Git.

The current Docker Compose configuration publishes the development database port on the host. Use a trusted development environment and avoid exposing this database to untrusted networks.

## 7. Example user workflow

1. Register an account and log in.
2. Create an event with a date, timezone and venue coordinates.
3. Add outdoor activities with rain and wind tolerances.
4. Define indoor fallback activities.
5. Fetch and save a live weather forecast.
6. Create an original plan and a wet weather alternative.
7. Schedule activities within each plan.
8. Select the plans and run a forecast stress test.
9. Review robustness scores, forecast exposure and the weakest activities.
10. Record the selected plan in the decision log.

The same event can be shared with other registered users through the membership system.

## 8. REST API

All API endpoints use the prefix `/api/v1`.

Protected endpoints require an authentication header:

```text
Authorization: Bearer <access_token>
```

Request and response bodies use JSON where applicable.

### Authentication

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/auth/register` | Register a user |
| POST | `/auth/login` | Authenticate and obtain a token |
| GET | `/users/me` | Retrieve the current user |

### Events

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/events` | Create an event |
| GET | `/events` | List accessible events |
| GET | `/events/{id}` | Retrieve an event |
| PATCH | `/events/{id}` | Update an event |
| DELETE | `/events/{id}` | Delete an event |

### Members

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/events/{id}/members` | List event members |
| POST | `/events/{id}/members` | Add a member |
| PATCH | `/events/{id}/members/{user_id}` | Update a member's role |
| DELETE | `/events/{id}/members/{user_id}` | Remove a member |

### Activities

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/events/{id}/activities` | Create an activity |
| GET | `/events/{id}/activities` | List event activities |
| GET | `/activities/{id}` | Retrieve an activity |
| PATCH | `/activities/{id}` | Update an activity |
| DELETE | `/activities/{id}` | Delete an activity |

### Plans and plan items

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/events/{id}/plans` | Create a plan |
| GET | `/events/{id}/plans` | List event plans |
| GET | `/plans/{id}` | Retrieve a plan and its items |
| PATCH | `/plans/{id}` | Rename a plan |
| DELETE | `/plans/{id}` | Delete a plan |
| POST | `/plans/{id}/items` | Schedule an activity |
| PATCH | `/plans/{id}/items/{item_id}` | Update a scheduled activity |
| DELETE | `/plans/{id}/items/{item_id}` | Remove a scheduled activity |

### Weather

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/events/{id}/weather` | Retrieve the latest saved forecast |
| POST | `/events/{id}/weather/refresh` | Fetch and save a live forecast |

### Comparisons

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/events/{id}/comparisons` | Run and save a stress test |
| GET | `/events/{id}/comparisons` | List saved comparisons |
| GET | `/comparisons/{id}` | Retrieve a saved comparison |

### Decisions

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/events/{id}/commit` | Record a plan decision |
| GET | `/events/{id}/decisions` | Retrieve the decision log |

### Operational endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/healthz` | Check application availability |
| GET | `/readyz` | Check database connectivity |
| GET | `/whoami` | Identify the serving application instance |

The full API contract is documented in [docs/API_SPEC.md](docs/API_SPEC.md).

## 9. HTTP status codes

| Code | Meaning |
|---|---|
| 200 | Successful retrieval or update |
| 201 | Resource successfully created |
| 204 | Resource successfully deleted |
| 400 | Invalid or malformed request |
| 401 | Missing or invalid authentication |
| 403 | Insufficient permissions |
| 404 | Resource not found or inaccessible |
| 409 | Resource conflict |
| 422 | Request validation failed |
| 502 | Invalid response from the weather provider |
| 503 | Service or upstream provider temporarily unavailable |

API errors include a short error code and a human readable message.

Example:

```json
{
  "error": "upstream_unavailable",
  "message": "Weather provider unavailable"
}
```

## 10. Database design and security

PostgreSQL stores the application's persistent information, including:

- Users
- Events
- Event memberships
- Activities
- Plans
- Plan items
- Weather snapshots
- Comparisons
- Decision logs

Event membership determines the permissions available to each user.

| Role | Permissions |
|---|---|
| Viewer | Read event information |
| Lead | Read event information and update permitted fields of assigned activities |
| Editor | Manage activities, plans, forecasts and comparisons |
| Organiser | Editor permissions, membership management, event deletion and final decision recording |

The application uses role specific database connections, parameterised SQL queries and PostgreSQL row-level security.

Database policies provide an additional layer of access control beyond the Flask application.

Passwords are hashed using Argon2. Authentication tokens are signed using a secret supplied through environment configuration.

The frontend stores authentication tokens in sessionStorage and uses textContent when displaying user controlled information.

See [docs/ROLE_DESIGN.md](docs/ROLE_DESIGN.md) for the detailed security design.

## 11. Weather API integration

The application retrieves hourly forecasts from Open-Meteo using the event date and venue coordinates.

The requested weather variables are:

- Precipitation probability (%)
- Precipitation (mm)
- Wind speed (km/h)
- Temperature (degrees Celsius)

Weather refreshes are restricted to events within the supported 14 day application forecast window.

The weather adapter applies request timeouts, retries temporary connection and server failures, and validates the structure of the provider response.

Successful forecasts are stored as database snapshots with a unique identifier, retrieval timestamp and expiry timestamp.

The cache lifetime is 60 minutes.

The weather GET endpoint retrieves the latest saved snapshot without contacting the external provider. Users with sufficient permissions can explicitly request a new live forecast.

If a live refresh fails, an existing cached snapshot remains available. The API returns an appropriate error and includes the cached snapshot identifier when available.

This reduces unnecessary external requests and allows comparisons to use a consistent forecast even when the provider is unavailable.

The failure demonstration procedure is documented in [docs/WEATHER_FAILURE_DEMO.md](docs/WEATHER_FAILURE_DEMO.md).

## 12. Forecast stress test methodology

The stress test evaluates how alternative event plans perform when weather conditions differ from the saved forecast.

Each simulation creates a modified version of the forecast using the following assumptions.

| Variable | Perturbation |
|---|---|
| Precipitation probability | Add normally distributed noise with mean 0 and standard deviation 15 percentage points |
| Wind speed | Multiply by a normally distributed factor with mean 1 and standard deviation 0.2 |
| Forecast timing | Randomly shift conditions by -2, -1, 0, 1 or 2 hours with equal probability |
| Temperature | Unchanged in the initial method |

Precipitation probabilities are restricted to the interval from 0% to 100%, and wind speeds cannot become negative.

At forecast boundaries, the nearest available hourly value is used.

All selected plans are evaluated against the same simulated forecast in each iteration.

An outdoor activity fails its weather tolerance check if precipitation probability or wind speed exceeds its specified maximum during the scheduled activity.

Indoor activities and selected indoor fallbacks are treated as unaffected by these weather tolerances.

A plan passes a simulation when all its scheduled activities remain within their tolerances.

The robustness score is calculated as:

```text
Robustness (%) = Successful simulations / Total simulations * 100
```

The comparison also reports:

- Activity exposure minutes under the original saved forecast.
- The proportion of simulations in which each activity fails.
- The weakest activity, when failures occur.

The API supports between 100 and 5,000 simulations. The frontend provides options for 500, 2,000 and 5,000 simulations.

### Reproducibility

Each comparison stores:

- Forecast snapshot identifier
- Random seed
- Number of simulations
- Method version
- Comparison results
- Creation timestamp

The same forecast, random seed, unchanged activity and plan definitions, and implementation produce reproducible results.

The simulation assumptions are illustrative rather than calibrated meteorological uncertainty estimates.

Consequently, robustness scores represent performance under the selected perturbation assumptions, not probabilities of real world event success.

See [docs/STRESS_TEST.md](docs/STRESS_TEST.md) for the original methodology and design assumptions.

## 13. Automated testing

Start the local database and configure the environment variables before running the tests.

On Windows:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

On Linux or macOS:

```bash
python -m pytest -v
```

The test suite includes coverage of application configuration, authentication, database policies, event membership, activities, plans, weather retrieval, forecast stress testing and comparisons.

Weather provider responses are mocked in automated tests to avoid unnecessary external API calls and provide repeatable results.

Stress test checks include:

- A hand calculated robustness score of 75%.
- A robustness score of 0% when all simulations fail.
- A robustness score of 100% when all simulations pass.
- Reproducibility using a fixed random seed.
- Valid bounds for perturbed weather values.
- Indoor fallback handling.
- Weather exposure calculations.

Integration tests also check that a failed live weather refresh does not remove an existing cached forecast.

The main event planning workflow has additionally been exercised locally through the browser using a real weather forecast.

On 6 December 2026, all 102 automated tests passed in the local development environment. Cloud deployment and performance verification remain separate validation steps.

## 14. Cloud deployment

Production deployment is managed by the team's deployment owner.

The application is packaged using the Dockerfile and deployed to Google Cloud Run through Cloud Build.

Cloud SQL provides the persistent PostgreSQL database.

Production database passwords and the JWT signing secret are supplied through Google Secret Manager.

The deployment script assumes that the Google Cloud project, database, secrets and required permissions have already been configured.

To deploy:

```bash
gcloud auth login
gcloud config set project <PROJECT_ID>
sh scripts/deploy.sh
```

The deployment script reports the service URL and performs an application health check.

### Deployment configuration

| Setting | Value |
|---|---|
| Cloud Run service | planb-api |
| Region | europe-west2 |
| CPU | 1 vCPU |
| Memory | 512 MiB |
| Minimum instances | 0 |
| Maximum instances | 3 |
| Request concurrency | 4 |
| Request timeout | 60 seconds |
| Gunicorn workers | 1 |
| Gunicorn threads | 8 |
| Cloud SQL instance | planb-db |
| Database | planb |

Cloud Run provides managed HTTPS, request distribution and automatic instance scaling.

The application connects to Cloud SQL through a Unix socket rather than exposing a database port through the application container.

Cloud Run permits public access to the service, while protected application endpoints enforce authentication and event specific permissions.

### Deployment verification

After deployment, check:

```bash
curl <SERVICE_URL>/api/v1/healthz
curl <SERVICE_URL>/api/v1/readyz
curl <SERVICE_URL>/api/v1/whoami
```

The application also includes an `X-Served-By` response header to help identify which instance handled a request.

## 15. Autoscaling and performance evaluation

The comparison endpoint performs genuine computational work by generating forecast variations and evaluating scheduled activities.

This workload was used to demonstrate Cloud Run autoscaling under concurrent demand.

The scaling experiment compared two configurations:

| Configuration | Run A | Run B |
|---|---|---|
| Maximum instances | 1 | 3 |
| Minimum instances | 1 | 1 |
| Concurrency | 4 | 4 |
| Simulated users | 40 | 40 |
| Test duration | 4 minutes | 4 minutes |

The experiment measured:

- Requests per second.
- Median response latency.
- 95th percentile response latency.
- Failed requests.
- Number of active application instances.
- Requests handled by each instance.

No artificial delays are added to the stress test to generate computational demand.

### Scaling experiment results

| Metric | Run A (Max 1 instance) | Run B (Max 3 instances) |
|---|---|---|
| Successful requests per second | Approximately 3 | Approximately 8 |
| Rejected requests (429) | 76% | 3% |
| Requests handled per instance | All on one instance | 658 / 627 / 627 |

The results demonstrate that increasing the maximum number of instances improved throughput and significantly reduced the percentage of rejected requests. The distribution of requests across three instances also demonstrates that Cloud Run successfully scaled the application under concurrent demand.

See [docs/SCALING_RESULTS.md](docs/SCALING_RESULTS.md) for the experiment results and [docs/SCALING_PLAYBOOK.md](docs/SCALING_PLAYBOOK.md) for the experiment procedure, troubleshooting and evidence requirements.

## 16. Shutdown and cost control

### Local development

Stop Flask using Ctrl+C.

Stop the database containers while preserving the data:

```bash
docker compose down
```

To completely reset the local database:

```bash
docker compose down -v
```

Warning: removing the volume permanently deletes the local database contents.

### Cloud resources

After scaling experiments, return the minimum instance count to zero:

```bash
gcloud run services update planb-api --region europe-west2 --min-instances 0
```

This allows Cloud Run to scale down when idle.

Cloud SQL and other provisioned resources may continue to incur charges independently of Cloud Run.

After assessment requirements have been satisfied, the deployment owner should review and remove unused cloud resources, including the Cloud Run service, Cloud SQL instance, stored container images and secrets where appropriate.

Cloud resources must not be deleted before the team's required demonstrations and assessment access are complete.

## 17. Limitations and future improvements

- Forecasts are limited to the application's supported forecast window.
- Weather perturbation parameters are modelling assumptions rather than empirically calibrated uncertainty estimates.
- Temperature is retrieved but is not currently used in the robustness calculations.
- Indoor fallbacks are assumed to be unaffected by outdoor weather conditions.
- The initial stress test assumes a regular hourly forecast. Irregular forecast hours, including daylight-saving transitions, require additional validation.
- Venue coordinates are entered manually.
- Reproducing a historical comparison requires unchanged activity and plan definitions.


Potential future improvements include calibrated weather uncertainty models, automatic venue coordinate lookup, additional weather tolerances and immutable copies of plan definitions for historical comparisons.

## 18. Acknowledgements and technical resources

Weather data is provided by [Open-Meteo](https://open-meteo.com/) under the CC BY 4.0 licence.

Weather API documentation:

https://open-meteo.com/en/docs

Relevant technology documentation:

- Python: https://docs.python.org/3/
- Flask: https://flask.palletsprojects.com/
- PostgreSQL: https://www.postgresql.org/docs/
- Psycopg: https://www.psycopg.org/psycopg3/docs/
- Requests: https://requests.readthedocs.io/
- Docker: https://docs.docker.com/
- Google Cloud Run: https://cloud.google.com/run/docs
- Google Cloud SQL: https://cloud.google.com/sql/docs
- Google Secret Manager: https://cloud.google.com/secret-manager/docs
- pytest: https://docs.pytest.org/
- Locust: https://docs.locust.io/

Never commit environment files, production passwords, authentication secrets, private keys or certificates.