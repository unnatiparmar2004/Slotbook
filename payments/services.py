import hashlib
import hmac
import logging
from typing import Any, Dict

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from bookings.cache import invalidate_venue_slots_cache
from bookings.models import Booking, BookingStatus
from payments.models import Payment, PaymentStatus, WebhookEvent
from venues.models import SlotStatus

logger = logging.getLogger(__name__)


def verify_razorpay_signature(raw_body: bytes, signature: str) -> bool:
    """
    Verifies the webhook signature using HMAC SHA256 against RAZORPAY_WEBHOOK_SECRET.
    """
    secret = getattr(settings, "RAZORPAY_WEBHOOK_SECRET", "")
    if not secret:
        logger.error("RAZORPAY_WEBHOOK_SECRET is not configured.")
        return False

    generated_signature = hmac.new(
        key=secret.encode("utf-8"),
        msg=raw_body,
        digestmod=hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(generated_signature, signature)


def create_payment_order(user, booking_id: int) -> Dict[str, Any]:
    """
    Creates a simulated or live Razorpay order for an active PENDING booking.
    Only the booking owner can initiate payment.
    """
    try:
        booking = Booking.objects.select_related("slot", "slot__venue").get(pk=booking_id)
    except Booking.DoesNotExist as exc:
        raise ValidationError({"booking_id": "Booking does not exist."}) from exc

    if booking.user != user and not user.is_staff:
        raise PermissionDenied("You can only pay for your own bookings.")

    if booking.status != BookingStatus.PENDING:
        raise ValidationError({"booking": f"Cannot create payment for booking with status '{booking.status}'."})

    if booking.expires_at <= timezone.now():
        raise ValidationError({"booking": "This booking hold has expired. Please select another slot."})

    amount_in_paise = int(booking.slot.price * 100)
    currency = "INR"

    order_id = f"order_{booking.id}_{int(timezone.now().timestamp())}"

    payment = Payment.objects.create(
        booking=booking,
        provider_payment_id=f"pay_pending_{order_id}",
        provider_order_id=order_id,
        amount=booking.slot.price,
        currency=currency,
        status=PaymentStatus.CREATED,
    )

    return {
        "order_id": order_id,
        "amount": amount_in_paise,
        "currency": currency,
        "key_id": getattr(settings, "RAZORPAY_KEY_ID", "rzp_test_placeholder_key"),
        "booking_id": booking.id,
        "payment_id": payment.id,
    }


def process_razorpay_webhook(event_id: str, payload: dict) -> Dict[str, Any]:
    """
    Processes incoming Razorpay webhook event idempotently.
    """
    with transaction.atomic():
        if WebhookEvent.objects.filter(event_id=event_id).exists():
            logger.info(f"Webhook event {event_id} already processed. Skipping.")
            return {"status": "already_processed", "event_id": event_id}

        event_type = payload.get("event", "")
        WebhookEvent.objects.create(
            event_id=event_id,
            event_type=event_type,
            payload=payload,
        )

        if event_type == "payment.captured":
            payment_entity = payload.get("payload", {}).get("payment", {}).get("entity", {})
            provider_payment_id = payment_entity.get("id")
            provider_order_id = payment_entity.get("order_id", "")
            notes = payment_entity.get("notes", {})

            booking_id = notes.get("booking_id")
            booking = None

            if booking_id:
                try:
                    booking = (
                        Booking.objects.select_for_update()
                        .select_related("slot", "slot__venue")
                        .get(pk=booking_id)
                    )
                except Booking.DoesNotExist:
                    pass

            if not booking and provider_order_id:
                existing_payment = Payment.objects.filter(provider_order_id=provider_order_id).first()
                if existing_payment:
                    booking = (
                        Booking.objects.select_for_update()
                        .select_related("slot", "slot__venue")
                        .get(pk=existing_payment.booking_id)
                    )

            if not booking:
                logger.warning(f"No booking found for captured payment {provider_payment_id}")
                return {"status": "booking_not_found"}

            now = timezone.now()

            payment, _ = Payment.objects.get_or_create(
                provider_payment_id=provider_payment_id,
                defaults={
                    "booking": booking,
                    "provider_order_id": provider_order_id,
                    "amount": booking.slot.price,
                    "currency": "INR",
                    "status": PaymentStatus.CREATED,
                },
            )

            if booking.status == BookingStatus.PENDING and booking.expires_at > now:
                booking.status = BookingStatus.CONFIRMED
                booking.save(update_fields=["status", "updated_at"])

                slot = booking.slot
                slot.status = SlotStatus.BOOKED
                slot.save(update_fields=["status", "updated_at"])

                payment.status = PaymentStatus.CAPTURED
                payment.save(update_fields=["status", "updated_at"])

                invalidate_venue_slots_cache(slot.venue_id, slot.start_time.date())
                logger.info(f"Payment {provider_payment_id} confirmed Booking #{booking.id}")
                return {"status": "confirmed", "booking_id": booking.id}
            else:
                payment.status = PaymentStatus.REFUNDED
                payment.save(update_fields=["status", "updated_at"])
                logger.warning(
                    f"Payment received for expired/cancelled Booking #{booking.id}. Marked payment {payment.id} for refund."
                )
                return {"status": "marked_for_refund", "booking_id": booking.id}

        return {"status": "ignored", "event_type": event_type}
