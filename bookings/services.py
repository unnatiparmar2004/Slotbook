import logging
import uuid
from datetime import timedelta
from typing import Optional

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from bookings.cache import invalidate_venue_slots_cache
from bookings.models import Booking, BookingStatus
from venues.models import Slot, SlotStatus

logger = logging.getLogger(__name__)

FAST_FAIL_LOCK_TIMEOUT = 10  # Seconds for redis lock hold


def _acquire_redis_slot_lock(slot_id: int) -> Optional[str]:
    """
    Attempts to acquire a short-lived Redis lock for early concurrency rejection.
    Returns the token if acquired, or None if another process holds it.
    Falls back to a local sentinel token if Redis is unavailable so DB row-locking still works.
    """
    lock_key = f"lock:slot:{slot_id}"
    token = str(uuid.uuid4())
    try:
        acquired = cache.add(lock_key, token, timeout=FAST_FAIL_LOCK_TIMEOUT)
        return token if acquired else None
    except Exception as exc:
        logger.warning(f"Redis lock unavailable for slot {slot_id}, falling back to DB lock: {exc}")
        return "no-redis-fallback"


def _schedule_booking_expiry(booking_id: int, eta) -> None:
    """
    Schedules the Celery expiry task, logging a warning if the broker is unavailable.
    """
    try:
        from bookings.tasks import expire_booking

        expire_booking.apply_async(args=[booking_id], eta=eta)
    except Exception as exc:
        logger.warning(f"Could not schedule Celery expiry for booking {booking_id}: {exc}")


def _release_redis_slot_lock(slot_id: int, token: Optional[str]) -> None:
    """
    Releases the Redis lock if it was acquired with this token.
    """
    if not token or token == "no-redis-fallback":
        return
    lock_key = f"lock:slot:{slot_id}"
    try:
        current_val = cache.get(lock_key)
        if current_val == token:
            cache.delete(lock_key)
    except Exception as exc:
        logger.warning(f"Error releasing Redis lock for slot {slot_id}: {exc}")


def create_booking(user, slot_id: int) -> Booking:
    """
    Atomic slot booking service with two-layer concurrency protection:
    1. Fast-fail Redis distributed lock (SET NX EX)
    2. PostgreSQL row-level lock (select_for_update) as the single source of truth.

    Sets slot to HELD, creates PENDING booking, sets expires_at (now + 10 min),
    and schedules Celery expiry task on transaction commit.
    """
    lock_token = _acquire_redis_slot_lock(slot_id)
    if not lock_token:
        raise ValidationError({"slot_id": "This slot is currently being booked by another user. Please try again shortly."})

    try:
        with transaction.atomic():
            try:
                slot = (
                    Slot.objects.select_for_update()
                    .select_related("venue")
                    .get(pk=slot_id)
                )
            except Slot.DoesNotExist:
                raise ValidationError({"slot_id": "Requested slot does not exist."})

            if slot.status != SlotStatus.AVAILABLE:
                raise ValidationError({"slot_id": f"Slot is no longer available (Current status: {slot.status})."})

            # Hold the slot
            slot.status = SlotStatus.HELD
            slot.save(update_fields=["status", "updated_at"])

            hold_minutes = getattr(settings, "BOOKING_HOLD_TIMEOUT_MINUTES", 10)
            expires_at = timezone.now() + timedelta(minutes=hold_minutes)

            booking = Booking.objects.create(
                user=user,
                slot=slot,
                status=BookingStatus.PENDING,
                expires_at=expires_at,
            )

            # Invalidate Redis slot cache for venue on this slot's date
            slot_date = slot.start_time.date()
            venue_id = slot.venue_id
            invalidate_venue_slots_cache(venue_id, slot_date)

            if not getattr(settings, "TESTING", False):
                eta = expires_at
                booking_id = booking.id
                transaction.on_commit(
                    lambda: _schedule_booking_expiry(booking_id, eta)
                )

            return booking
    finally:
        _release_redis_slot_lock(slot_id, lock_token)


def cancel_booking(user, booking_id: int) -> Booking:
    with transaction.atomic():
        try:
            booking = (
                Booking.objects.select_for_update()
                .select_related("slot", "slot__venue")
                .get(pk=booking_id)
            )
        except Booking.DoesNotExist:
            raise ValidationError({"booking_id": "Booking not found."})

        if booking.user != user and not user.is_staff:
            raise PermissionDenied("You do not have permission to cancel this booking.")

        if booking.status in [BookingStatus.CANCELLED, BookingStatus.EXPIRED]:
            raise ValidationError({"booking": f"Cannot cancel a booking that is already {booking.status}."})

        slot = booking.slot
        booking.status = BookingStatus.CANCELLED
        booking.save(update_fields=["status", "updated_at"])

        slot.status = SlotStatus.AVAILABLE
        slot.save(update_fields=["status", "updated_at"])

        invalidate_venue_slots_cache(slot.venue_id, slot.start_time.date())
        return booking
