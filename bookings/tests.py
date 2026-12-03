import threading
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connection
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from accounts.models import UserRole
from bookings.models import Booking, BookingStatus
from bookings.services import cancel_booking, create_booking
from bookings.tasks import expire_booking, expire_stale_bookings
from venues.models import Slot, SlotStatus, Venue

User = get_user_model()


@pytest.fixture(autouse=True)
def clear_redis_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.mark.django_db(transaction=True)
class TestBookingServiceAndConcurrency:
    def setup_method(self):
        self.client = APIClient()

        # Venue owner
        self.owner = User.objects.create_user(
            username="owner_book",
            email="owner_book@example.com",
            password="Password123!",
            role=UserRole.OWNER,
        )

        # Primary customer
        self.customer1 = User.objects.create_user(
            username="customer_one",
            email="cust1@example.com",
            password="Password123!",
            role=UserRole.CUSTOMER,
        )

        # Secondary customer
        self.customer2 = User.objects.create_user(
            username="customer_two",
            email="cust2@example.com",
            password="Password123!",
            role=UserRole.CUSTOMER,
        )

        # Sample venue
        self.venue = Venue.objects.create(
            owner=self.owner,
            name="Grand Sports Arena",
            location="West End",
            category="Turf",
            price_per_slot=Decimal("1000.00"),
        )

        # Sample slot
        start_time = timezone.now() + timedelta(days=1)
        self.slot = Slot.objects.create(
            venue=self.venue,
            start_time=start_time,
            end_time=start_time + timedelta(hours=1),
            price=Decimal("1000.00"),
            status=SlotStatus.AVAILABLE,
        )

    def test_concurrency_10_threads_one_succeeds_nine_fail(self):
        """
        10 threads simultaneously try to book the exact same slot.
        Exactly 1 must succeed and exactly 9 must fail with ValidationError.
        """
        success_bookings = []
        validation_errors = []
        unexpected_errors = []
        lock = threading.Lock()

        # Pre-create 10 users for 10 threads
        customers = [
            User.objects.create_user(
                username=f"thread_user_{i}",
                email=f"thread_{i}@example.com",
                password="Password123!",
                role=UserRole.CUSTOMER,
            )
            for i in range(10)
        ]

        def try_booking(user):
            connection.close()
            try:
                b = create_booking(user=user, slot_id=self.slot.id)
                with lock:
                    success_bookings.append(b)
            except ValidationError as val_err:
                with lock:
                    validation_errors.append(val_err)
            except Exception as other_err:
                with lock:
                    unexpected_errors.append(other_err)
            finally:
                connection.close()

        threads = [threading.Thread(target=try_booking, args=(customers[i],)) for i in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(unexpected_errors) == 0, f"Expected 0 unexpected errors, got: {unexpected_errors}"
        assert len(success_bookings) == 1, f"Expected 1 success, got {len(success_bookings)}"
        assert len(validation_errors) == 9, f"Expected 9 ValidationErrors, got {len(validation_errors)}"

        # Check DB state
        self.slot.refresh_from_db()
        assert self.slot.status == SlotStatus.HELD

        active_bookings = Booking.objects.filter(
            slot=self.slot,
            status__in=[BookingStatus.PENDING, BookingStatus.CONFIRMED],
        )
        assert active_bookings.count() == 1

    def test_expire_booking_frees_slot_and_is_idempotent(self):
        """
        expire_booking task frees the slot and can be executed multiple times safely.
        """
        booking = create_booking(user=self.customer1, slot_id=self.slot.id)
        self.slot.refresh_from_db()
        assert self.slot.status == SlotStatus.HELD
        assert booking.status == BookingStatus.PENDING

        # Run expiry
        result1 = expire_booking(booking.id)
        assert result1 is True

        booking.refresh_from_db()
        self.slot.refresh_from_db()
        assert booking.status == BookingStatus.EXPIRED
        assert self.slot.status == SlotStatus.AVAILABLE

        # Running again is safe (idempotent, returns False since already EXPIRED)
        result2 = expire_booking(booking.id)
        assert result2 is False
        assert booking.status == BookingStatus.EXPIRED
        assert self.slot.status == SlotStatus.AVAILABLE

    def test_expire_stale_bookings_picks_only_expired_pending(self):
        """
        Celery Beat periodic task picks only PENDING bookings whose expires_at is past.
        """
        past_time = timezone.now() - timedelta(minutes=5)
        booking_expired = Booking.objects.create(
            user=self.customer1,
            slot=self.slot,
            status=BookingStatus.PENDING,
            expires_at=past_time,
        )
        self.slot.status = SlotStatus.HELD
        self.slot.save()

        start2 = timezone.now() + timedelta(days=2)
        slot2 = Slot.objects.create(
            venue=self.venue,
            start_time=start2,
            end_time=start2 + timedelta(hours=1),
            price=Decimal("1000.00"),
            status=SlotStatus.HELD,
        )
        booking_future = Booking.objects.create(
            user=self.customer2,
            slot=slot2,
            status=BookingStatus.PENDING,
            expires_at=timezone.now() + timedelta(minutes=10),
        )

        expired_count = expire_stale_bookings()
        assert expired_count == 1

        booking_expired.refresh_from_db()
        booking_future.refresh_from_db()
        self.slot.refresh_from_db()
        slot2.refresh_from_db()

        assert booking_expired.status == BookingStatus.EXPIRED
        assert self.slot.status == SlotStatus.AVAILABLE
        assert booking_future.status == BookingStatus.PENDING
        assert slot2.status == SlotStatus.HELD

    def test_user_cannot_cancel_another_users_booking(self):
        booking = create_booking(user=self.customer1, slot_id=self.slot.id)
        from rest_framework.exceptions import PermissionDenied
        with pytest.raises(PermissionDenied):
            cancel_booking(user=self.customer2, booking_id=booking.id)

    def test_booking_already_held_or_booked_slot_returns_error(self):
        create_booking(user=self.customer1, slot_id=self.slot.id)
        with pytest.raises(ValidationError):
            create_booking(user=self.customer2, slot_id=self.slot.id)


@pytest.mark.django_db
class TestBookingAPIs:
    def setup_method(self):
        self.client = APIClient()
        self.owner = User.objects.create_user(
            username="api_owner",
            password="Password123!",
            role=UserRole.OWNER,
        )
        self.customer1 = User.objects.create_user(
            username="api_customer_1",
            password="Password123!",
            role=UserRole.CUSTOMER,
        )
        self.customer2 = User.objects.create_user(
            username="api_customer_2",
            password="Password123!",
            role=UserRole.CUSTOMER,
        )
        self.venue = Venue.objects.create(
            owner=self.owner,
            name="API Arena",
            location="Downtown",
            price_per_slot=Decimal("1200.00"),
        )
        start = timezone.now() + timedelta(days=1)
        self.slot = Slot.objects.create(
            venue=self.venue,
            start_time=start,
            end_time=start + timedelta(hours=1),
            price=Decimal("1200.00"),
            status=SlotStatus.AVAILABLE,
        )

    def test_create_booking_api_success(self):
        self.client.force_authenticate(user=self.customer1)
        response = self.client.post("/api/bookings/", {"slot_id": self.slot.id}, format="json")
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["status"] == BookingStatus.PENDING
        assert response.data["slot"]["id"] == self.slot.id

    def test_owner_cannot_create_booking(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.post("/api/bookings/", {"slot_id": self.slot.id}, format="json")
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_cancel_booking_api(self):
        self.client.force_authenticate(user=self.customer1)
        book_res = self.client.post("/api/bookings/", {"slot_id": self.slot.id}, format="json")
        booking_id = book_res.data["id"]

        cancel_res = self.client.post(f"/api/bookings/{booking_id}/cancel/")
        assert cancel_res.status_code == status.HTTP_200_OK
        assert cancel_res.data["booking"]["status"] == BookingStatus.CANCELLED

        self.slot.refresh_from_db()
        assert self.slot.status == SlotStatus.AVAILABLE

    def test_user_sees_only_their_own_bookings(self):
        """
        Verify GET /api/bookings/ returns only bookings belonging to the authenticated user.
        """
        # Create booking for customer 1
        create_booking(user=self.customer1, slot_id=self.slot.id)

        # Create slot and booking for customer 2
        start2 = timezone.now() + timedelta(days=2)
        slot2 = Slot.objects.create(
            venue=self.venue,
            start_time=start2,
            end_time=start2 + timedelta(hours=1),
            price=Decimal("1200.00"),
            status=SlotStatus.AVAILABLE,
        )
        create_booking(user=self.customer2, slot_id=slot2.id)

        # Authenticate as customer 1
        self.client.force_authenticate(user=self.customer1)
        response = self.client.get("/api/bookings/")
        assert response.status_code == status.HTTP_200_OK
        results = response.data.get("results", response.data)
        assert len(results) == 1
        assert results[0]["user"]["username"] == "api_customer_1"

        # Authenticate as customer 2
        self.client.force_authenticate(user=self.customer2)
        response = self.client.get("/api/bookings/")
        assert response.status_code == status.HTTP_200_OK
        results = response.data.get("results", response.data)
        assert len(results) == 1
        assert results[0]["user"]["username"] == "api_customer_2"

    def test_slots_by_date_returns_updated_status_after_booking_cache_invalidation(self):
        """
        Verify that slot-by-date API caches slot availability, and booking the slot
        invalidates the Redis cache so the next call immediately reflects HELD.
        """
        slot_date = self.slot.start_time.date().strftime("%Y-%m-%d")
        url = f"/api/venues/{self.venue.id}/slots/?date={slot_date}"

        # 1. First fetch (populates Redis cache with AVAILABLE)
        res1 = self.client.get(url)
        assert res1.status_code == status.HTTP_200_OK
        data1 = res1.data.get("results", res1.data)
        assert len(data1) == 1
        assert data1[0]["status"] == SlotStatus.AVAILABLE

        # 2. Book the slot as customer
        self.client.force_authenticate(user=self.customer1)
        book_res = self.client.post("/api/bookings/", {"slot_id": self.slot.id}, format="json")
        assert book_res.status_code == status.HTTP_201_CREATED

        # 3. Subsequent fetch MUST return HELD (validating cache invalidation)
        self.client.force_authenticate(user=None)
        res2 = self.client.get(url)
        assert res2.status_code == status.HTTP_200_OK
        data2 = res2.data.get("results", res2.data)
        assert len(data2) == 1
        assert data2[0]["status"] == SlotStatus.HELD
