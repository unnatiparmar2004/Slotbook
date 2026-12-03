import logging

from celery import shared_task
from django.db import transaction
from django.utils import timezone

from bookings.cache import invalidate_venue_slots_cache
from bookings.models import Booking, BookingStatus
from venues.models import SlotStatus

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3)
def expire_booking(self, booking_id: int) -> bool:
    """
    Celery task that expires an unpaid PENDING booking and releases its slot back to AVAILABLE.
    Safe to execute multiple times (idempotent).
    """
    logger.info(f"Running expire_booking for booking #{booking_id}")
    try:
        with transaction.atomic():
            try:
                booking = (
                    Booking.objects.select_for_update()
                    .select_related("slot", "slot__venue")
                    .get(pk=booking_id)
                )
            except Booking.DoesNotExist:
                logger.warning(f"Booking #{booking_id} does not exist for expiry.")
                return False

            # Only expire if still in PENDING state
            if booking.status != BookingStatus.PENDING:
                logger.info(
                    f"Booking #{booking_id} is in status '{booking.status}'. Skipping expiry."
                )
                return False

            booking.status = BookingStatus.EXPIRED
            booking.save(update_fields=["status", "updated_at"])

            slot = booking.slot
            # Free slot if held
            if slot.status == SlotStatus.HELD:
                slot.status = SlotStatus.AVAILABLE
                slot.save(update_fields=["status", "updated_at"])

            # Invalidate Redis cache for this date
            invalidate_venue_slots_cache(slot.venue_id, slot.start_time.date())
            logger.info(f"Booking #{booking_id} expired successfully and slot #{slot.id} released.")
            return True

    except Exception as exc:
        logger.error(f"Error expiring booking #{booking_id}: {exc}")
        raise self.retry(exc=exc, countdown=5)


@shared_task
def expire_stale_bookings() -> int:
    """
    Celery Beat cron task running every minute as a safety net.
    Finds all PENDING bookings where expires_at <= now and triggers expiry.
    """
    now = timezone.now()
    stale_booking_ids = list(
        Booking.objects.filter(
            status=BookingStatus.PENDING,
            expires_at__lte=now,
        ).values_list("id", flat=True)[:100]
    )

    if not stale_booking_ids:
        return 0

    expired_count = 0
    for booking_id in stale_booking_ids:
        if expire_booking(booking_id):
            expired_count += 1

    logger.info(f"Celery Beat safety net processed {expired_count} stale bookings.")
    return expired_count

