# Seat Reservation Service

A small event seat reservation API built to practice Kubernetes hands-on, by moving a multi-component application onto it step by step.

The service itself is intentionally simple: a seat can be held for a few minutes, then confirmed, and an expired hold frees the seat again. The focus of the project is the deployment side: taking a plain FastAPI app and running it on Kubernetes, one resource at a time.

## Goals

- Run a multi-component application (API, PostgreSQL, Redis) on Kubernetes using kind.
- Work with the core resources and see how they fit together: Namespace, Deployment, Service, Secret, ConfigMap, PersistentVolumeClaim and CronJob.
- Practice the operational side: health probes, resource requests and limits, multiple replicas, rolling updates and rollbacks.
- Dig into how configuration and credentials are handled: the real Secret file is git-ignored, only an example file is committed.

## The application

- **FastAPI** exposes the API.
- **PostgreSQL** stores events, seats and reservations.
- **Redis** keeps the temporary hold on a seat. The key expires on its own after `HOLD_SECONDS` (default 300).
- A seat is claimed with a conditional `UPDATE ... WHERE status = ...`, so concurrent requests cannot double book it. The loser gets `409 Conflict`.

### Endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/events` | Create an event with its seats |
| GET | `/events/{id}/seats` | List seats and their status |
| POST | `/seats/{id}/reservations` | Hold a seat |
| POST | `/reservations/{id}/confirm` | Confirm a held seat |
| GET | `/health` | Liveness check |
| GET | `/ready` | Readiness check (database and Redis) |

## Run locally

```bash
docker compose up --build
```

The API is served on `http://localhost:8000`, interactive docs on `/docs`.

## Run on Kubernetes

Requirements: Docker, kind, kubectl.

```bash
kind create cluster --name seats
docker build -t seat-reservation-api:0.3 .
kind load docker-image seat-reservation-api:0.3 --name seats
```

Create the database credentials from the example file. The real file is git-ignored and must never be committed.

```bash
cp k8s/postgres-secret.example.yaml k8s/postgres-secret.yaml
# replace the placeholder password in k8s/postgres-secret.yaml
```

Apply the manifests:

```bash
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/postgres-secret.yaml
kubectl apply -f k8s/postgres-pvc.yaml
kubectl apply -f k8s/postgres-deployment.yaml -f k8s/postgres-service.yaml
kubectl apply -f k8s/redis-deployment.yaml -f k8s/redis-service.yaml
kubectl apply -f k8s/app-configmap.yaml
kubectl apply -f k8s/api-deployment.yaml
kubectl apply -f k8s/cleanup-cronjob.yaml
```

Reach the API:

```bash
kubectl port-forward svc/api 8000:8000 -n seat-reservation
```

## Kubernetes design

Everything runs in the `seat-reservation` namespace.

| Resource | Role |
|---|---|
| `api` Deployment | Two replicas of the FastAPI app |
| `postgres` Deployment | One pod, `Recreate` strategy because the volume is ReadWriteOnce |
| `postgres-data` PVC | Keeps database files across pod restarts |
| `redis` Deployment | Stores seat holds |
| Services | Stable DNS names (`postgres`, `redis`, `api`) in front of changing pod IPs |
| `postgres-credentials` Secret | Database user, password and name |
| `api-config` ConfigMap | Non-secret settings: `REDIS_URL`, `HOLD_SECONDS` |
| `expired-holds-cleanup` CronJob | Releases seats whose hold expired |

**Configuration.** Plain settings come from a ConfigMap, credentials from a Secret. The API builds `DATABASE_URL` from the Secret values using `$(VAR)` expansion. A Secret is only base64 encoded, not encrypted.

**Health checks.** The liveness probe calls `/health` and restarts a stuck container. The readiness probe calls `/ready`, which checks PostgreSQL and Redis, so a pod that cannot reach its dependencies receives no traffic.

**Cleanup job.** Redis drops an expired hold by itself, but the seat row in PostgreSQL stays `held`. The CronJob runs `python -m app.cleanup` every minute with the same image as the API and sets those seats back to `available`. `concurrencyPolicy: Forbid` prevents overlapping runs and `backoffLimit` limits retries.

**Resources.** Every workload has CPU and memory requests and limits. A container that exceeds its memory limit is killed and restarted.

**Updates.** The API uses a rolling update with `maxSurge: 1` and `maxUnavailable: 0`: a new pod must become ready before an old one is removed. A bad release stops at the readiness check and the old pods keep serving.

```bash
kubectl set image deployment/api api=seat-reservation-api:0.4 -n seat-reservation
kubectl rollout status deployment/api -n seat-reservation
kubectl rollout undo deployment/api -n seat-reservation
```

## Configuration

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./reservations.db` | SQLAlchemy connection string |
| `REDIS_URL` | – | Redis connection string |
| `HOLD_SECONDS` | `300` | How long a seat hold lasts |
