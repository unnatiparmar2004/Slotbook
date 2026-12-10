# SlotBook 🏟️

A production-grade, backend-focused slot booking platform for venues (turfs, clinics, and salons) featuring two-layer concurrency protection, distributed caching, scheduled slot expiry, and idempotent payment webhooks.

---

## 🌟 Key Features

- **Double-Booking Prevention**: Two-layer concurrency architecture:
  1. High-throughput Redis `SET NX EX` distributed lock to reject overlapping bursts.
  2. PostgreSQL row-level `select_for_update()` lock within an isolated database transaction as the absolute source of truth.
  3. Database-level partial unique index constraint enforcing that a slot can never hold more than one active (`PENDING` or `CONFIRMED`) booking.
- **Automated Expiry & Periodic Reconciliation**:
  - Exact-timing Celery task (`expire_booking`) scheduled on transaction commit for 10-minute hold release.
  - Celery Beat cron safety net (`expire_stale_bookings`) firing every minute to sweep missed tasks and unreleased holds.
- **Distributed Redis Cache**:
  - Caches venue slot availability per date (`slots:venue:{id}:date:{YYYY-MM-DD}`).
  - Instant cache invalidation across all slot lifecycle changes (hold, book, expire, cancel).
- **Idempotent Razorpay Webhooks**:
  - HMAC SHA256 signature verification.
  - `WebhookEvent` database deduplication.
  - Late payment safety: payments arriving after slot hold expiry are safely marked for refund rather than confirming the slot.
- **Role-Based Access Control**:
  - `CUSTOMER`: Book slots, view my bookings, cancel reservations, pay online.
  - `OWNER`: Create & update owned venues, add slots with custom pricing.
- **RESTful API & Interactive Swagger**: Full OpenAPI schema documented with `drf-spectacular`.
- **Clean Neutral Frontend**: Vanilla JavaScript with separated HTML, CSS, and JS. Real-time slot availability polling (every 5 seconds) and interactive 10:00 checkout countdown timer.

---

## 🛠️ Tech Stack

- **Backend**: Python 3.12, Django 5.1, Django REST Framework
- **Authentication**: JWT via `djangorestframework-simplejwt`
- **Database**: PostgreSQL 16
- **Cache & Message Broker**: Redis 7
- **Task Queue & Scheduler**: Celery 5.4 + Celery Beat
- **Payments**: Razorpay API (Test Mode) + Webhooks
- **Documentation**: `drf-spectacular` (Swagger UI & Redoc)
- **Testing & Quality**: `pytest`, `pytest-django`, `pytest-cov`, `ruff`
- **Containers**: Docker, Docker Compose
- **Frontend**: Django Templates + Vanilla JavaScript + CSS3

---

## 🏗️ Architecture Diagram

```mermaid
flowchart TD
    Client["Web / Mobile Client"]
    Web["Django Web App (Gunicorn / Runserver)"]
    Redis[("Redis 7\nCache & Fast-Fail Lock & Celery Broker")]
    Postgres[("PostgreSQL 16\nSource of Truth & Row Locks")]
    Worker["Celery Worker\nAsync Task Processor"]
    Beat["Celery Beat\nCron Scheduler (1 min)"]
    Razorpay["Razorpay Gateway"]

    Client -->|HTTP / JWT| Web
    Web -->|"1. Fast-fail Lock: SET NX"| Redis  
    Web -->|"2. Row Lock: select_for_update"| Postgres
    Web -->|"Cache Queries / Invalidate"| Redis
    Web -->|"Schedule Expiry: on_commit"| Redis
    Redis -->|Deliver Tasks| Worker
    Worker -->|Release Expired Holds| Postgres
    Beat -->|Sweep Stale Holds Every Min| Redis
    Razorpay -->|"Webhook: payment.captured"| Web
```

---

## 🔄 Booking Lifecycle Flow

```mermaid
sequenceDiagram
    autonumber
    actor Customer
    participant Web as Django API
    participant Redis as Redis Cache
    participant DB as PostgreSQL
    participant Celery as Celery / Beat

    Customer->>Web: POST /api/bookings/ {slot_id}
    Web->>Redis: SET lock:slot:{slot_id} NX EX 10
    alt Redis lock busy
        Web-->>Customer: 400 Slot currently being booked
    else Redis lock acquired
        Web->>DB: BEGIN TRANSACTION
        Web->>DB: SELECT * FROM venues_slot WHERE id = {slot_id} FOR UPDATE
        alt Slot != AVAILABLE
            Web->>DB: ROLLBACK
            Web->>Redis: Release lock
            Web-->>Customer: 400 Slot no longer available
        else Slot == AVAILABLE
            Web->>DB: UPDATE venues_slot SET status = 'HELD'
            Web->>DB: INSERT INTO bookings_booking (status='PENDING', expires_at=now+10m)
            Web->>DB: COMMIT
            Web->>Redis: Invalidate venue date cache
            Web->>Celery: Schedule expire_booking(eta=expires_at)
            Web->>Redis: Release lock
            Web-->>Customer: 201 Created (Booking Pending)
        end
    end

    Customer->>Web: POST /api/payments/create-order/ {booking_id}
    Web-->>Customer: 201 {order_id, amount, key_id}
    Customer->>Razorpay: Complete Payment

    Razorpay->>Web: POST /api/payments/webhook/ (payment.captured)
    Web->>DB: Verify signature & Check WebhookEvent(event_id)
    alt Webhook duplicate
        Web-->>Razorpay: 200 OK (already_processed)
    else First arrival
        Web->>DB: SELECT * FROM bookings_booking FOR UPDATE
        alt Booking is PENDING and not expired
            Web->>DB: UPDATE Booking -> CONFIRMED, Slot -> BOOKED, Payment -> CAPTURED
            Web->>Redis: Invalidate venue date cache
            Web-->>Razorpay: 200 OK (confirmed)
        else Booking expired
            Web->>DB: UPDATE Payment -> REFUNDED (Slot stays free)
            Web-->>Razorpay: 200 OK (marked_for_refund)
        end
    end
```

---

## 🚀 Running the Project

### Prerequisites
- Docker & Docker Compose installed.

### Step 1: Clone and Configure Environment
```bash
cp .env.example .env
```

### Step 2: Start All Services via Docker
```bash
docker compose up --build
```
This boots 5 containerized services:
- `slotbook_postgres` on port `5435:5432`
- `slotbook_redis` on port `6379:6379`
- `slotbook_web` on port `8000:8000`
- `slotbook_celery_worker` (4 concurrency workers)
- `slotbook_celery_beat` (Safety net scheduler)

### Step 3: Seed Demonstration Data
In a new terminal:
```bash
docker compose exec web python manage.py seed_demo
```
This generates:
- **Owner Account**: `owner_demo` (Password: `owner123`)
- **Customer Account**: `customer_demo` (Password: `customer123`)
- **Venues**: *Downtown Football Arena* & *Glow & Care Wellness Spa*
- **Slots**: 1-hour slots configured across the next 7 days.

### Step 4: Access the Application
- **Web Application**: [http://localhost:8000/](http://localhost:8000/)
- **Swagger Interactive API**: [http://localhost:8000/api/docs/](http://localhost:8000/api/docs/)
- **OpenAPI Schema**: [http://localhost:8000/api/schema/](http://localhost:8000/api/schema/)
- **Django Admin**: [http://localhost:8000/admin/](http://localhost:8000/admin/)

---

## ⚙️ Environment Variables

| Variable | Description | Default |
|---|---|---|
| `SECRET_KEY` | Django cryptographic secret key | - |
| `DEBUG` | Debug mode toggle | `True` (dev) / `False` (prod) |
| `ALLOWED_HOSTS` | Comma-separated allowed hostnames | `localhost,127.0.0.1,web` |
| `CSRF_TRUSTED_ORIGINS` | Trusted origins for CSRF validation | `http://localhost:8000` |
| `POSTGRES_DB` | Database name | `slotbook_db` |
| `POSTGRES_USER` | Database username | `slotbook_user` |
| `POSTGRES_PASSWORD` | Database password | `slotbook_password` |
| `POSTGRES_HOST` | Database host | `postgres` |
| `POSTGRES_PORT` | Database port | `5432` |
| `REDIS_URL` | Redis cache URL | `redis://redis:6379/0` |
| `CELERY_BROKER_URL` | Celery broker URL | `redis://redis:6379/1` |
| `CELERY_RESULT_BACKEND`| Celery backend URL | `redis://redis:6379/2` |
| `RAZORPAY_KEY_ID` | Razorpay public key ID | `rzp_test_placeholder_key` |
| `RAZORPAY_KEY_SECRET` | Razorpay secret key | `rzp_test_placeholder_secret`|
| `RAZORPAY_WEBHOOK_SECRET` | Razorpay webhook signing secret | `rzp_test_webhook_secret` |
| `BOOKING_HOLD_TIMEOUT_MINUTES` | Minutes a slot stays held | `10` |

---

## 🧪 Running Automated Tests

Run the test suite against live PostgreSQL and Redis:
```bash
# Run all tests
pytest --ds=slotbook.settings.test

# Run tests with coverage report
pytest --cov=. --cov-config=.coveragerc --cov-report=term-missing --ds=slotbook.settings.test

# Run Ruff linter
ruff check .
```

---

## 💡 Challenges Solved

### 1. High-Concurrency Double Booking
- **Problem**: When dozens of concurrent requests target the same slot simultaneously, conventional read-then-write code creates race conditions, allowing multiple users to book the same slot.
- **Solution**:
  - **Fast-fail Redis lock**: `cache.add(f"lock:slot:{slot_id}", token, timeout=10)` acts as an initial gatekeeper, turning away excess parallel attempts before database connection contention occurs.
  - **Row-level lock (`select_for_update`)**: The database transaction locks the target `Slot` row. Only 1 thread executes the write; all 9 other threads immediately fail cleanly with `ValidationError`.
  - **Database Partial Unique Constraint**:
    ```python
    models.UniqueConstraint(
        fields=["slot"],
        condition=models.Q(status__in=["PENDING", "CONFIRMED"]),
        name="unique_active_booking_per_slot",
    )
    ```

### 2. Idempotent Payment Webhooks
- **Problem**: Payment gateways can deliver webhooks multiple times due to transient network retries.
- **Solution**:
  - The webhook handler uses the gateway's event ID inside an atomic transaction:
    ```python
    if WebhookEvent.objects.filter(event_id=event_id).exists():
        return {"status": "already_processed"}
    ```
  - If a webhook has already been processed, it immediately acknowledges `200 OK` without duplicating actions or re-modifying balances.

### 3. Slot Hold Expiry & Safety Nets
- **Problem**: If an async task queue worker crashes or delays, held slots might stay locked indefinitely.
- **Solution**:
  - Celery Beat executes `expire_stale_bookings` every minute, querying `Booking.objects.filter(status='PENDING', expires_at__lte=now)`. This acts as a background safety net guaranteeing that held slots are always returned to the public pool.

### 4. Late Payment Handling
- **Problem**: A customer opens Razorpay Checkout, waits 15 minutes (past the 10-minute hold window), and completes payment after their slot was released and booked by someone else.
- **Solution**:
  - When `payment.captured` arrives, the webhook evaluates `booking.status == PENDING and booking.expires_at > now()`.
  - If expired, the booking is **not** confirmed and the slot is **not** taken. Instead, the payment is recorded with status `REFUNDED`, protecting both venues and customers from overbooking collisions.

---

## 📌 Known Limitations

- **Refund Execution**: The platform records refunds with status `REFUNDED` and preserves audit trails, but automatic settlement refund dispatch via the Razorpay Refund REST API requires a live Razorpay merchant account.
- **Live Updates**: Live availability updates currently use client-side interval polling (every 5 seconds) rather than WebSockets / Django Channels.

---


---

## Internal Mock Payment System (Demo Mode)

> **Notice:** SlotBook uses an **internal simulated payment gateway** (`DEMO PAYMENT – NO REAL MONEY WILL BE CHARGED`). No third-party payment provider (Razorpay, Stripe, Cashfree), API keys, or real financial transactions are used.

### Booking & Payment Workflow
1. **Slot Selection & Hold**: Selecting a slot creates a `PENDING` booking with a 10-minute hold (`expires_at`) and marks the slot `HELD`.
2. **Checkout (`/checkout/<booking_id>/`)**: Displays booking reference, venue, slot time, customer details, server-computed amount, and a 10-minute countdown timer.
3. **Simulated Payment**: Users choose a simulated method (`UPI`, `CARD`, `NET_BANKING`, `WALLET`) and a deterministic outcome (`Simulate Success` or `Simulate Failure`).
4. **Backend Processing (`POST /api/payments/mock/process/`)**:
   - Validates booking ownership, `PENDING` status, non-expiry, and amount.
   - Uses `transaction.atomic()` + `select_for_update()` and a database `UniqueConstraint` to prevent duplicate successful payments.
   - **On `SUCCESS`**: Creates a `Payment` record (`SUCCESS`), sets `Booking.status = CONFIRMED`, sets `Slot.status = BOOKED`, and invalidates slot cache.
   - **On `FAILED`**: Creates a `Payment` record (`FAILED`) and keeps `Booking.status = PENDING` so the user can retry while the hold is active.
5. **Payment History & Receipt**:
   - View all attempts at `/payment-history/` (`GET /api/payments/history/`).
   - View/print/download simulated receipts at `/receipt/<booking_id>/` (`GET /api/payments/receipt/<booking_id>/download/`).

### Running Migrations & Tests
```bash
python manage.py makemigrations payments
python manage.py migrate
pytest payments/tests.py
```
