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


# ---------------------------------------------------------------------------
# Internal Mock Payment Gateway Services
# ---------------------------------------------------------------------------

import uuid
from decimal import Decimal, InvalidOperation
from payments.models import PaymentMethod


def generate_booking_reference(booking: Booking) -> str:
    """Return a deterministic, human-readable booking reference."""
    return f"SB-{booking.created_at.strftime('%Y%m%d')}-{booking.id:05d}"


def generate_transaction_id() -> str:
    """Generate a unique mock transaction reference for each payment attempt."""
    return f"TXN-DEMO-{uuid.uuid4().hex[:12].upper()}"


def _expire_booking_if_needed(booking: Booking) -> bool:
    """
    Backend-side expiry check. If a PENDING booking has passed expires_at,
    mark it EXPIRED and release its slot back to AVAILABLE.
    Returns True if the booking was expired.
    """
    if booking.status == BookingStatus.PENDING and booking.expires_at <= timezone.now():
        booking.status = BookingStatus.EXPIRED
        booking.save(update_fields=["status", "updated_at"])

        slot = booking.slot
        if slot.status == SlotStatus.HELD:
            slot.status = SlotStatus.AVAILABLE
            slot.save(update_fields=["status", "updated_at"])

        invalidate_venue_slots_cache(slot.venue_id, slot.start_time.date())
        return True
    return False


def initiate_mock_payment(user, booking_id: int) -> Dict[str, Any]:
    """
    Validates a booking for mock checkout and returns server-computed summary details.
    Never trusts frontend-submitted prices.
    """
    with transaction.atomic():
        try:
            booking = (
                Booking.objects.select_for_update()
                .select_related("slot", "slot__venue", "user")
                .get(pk=booking_id)
            )
        except Booking.DoesNotExist as exc:
            raise ValidationError({"booking_id": "Booking does not exist."}) from exc

        if booking.user != user and not user.is_staff:
            raise PermissionDenied("You can only pay for your own bookings.")

        if _expire_booking_if_needed(booking):
            raise ValidationError({"booking": "This booking hold has expired. Please select another slot."})

        if booking.status != BookingStatus.PENDING:
            raise ValidationError({"booking": f"Cannot initiate payment for booking with status '{booking.status}'."})

        if Payment.objects.filter(
            booking=booking,
            status__in=[PaymentStatus.SUCCESS, PaymentStatus.CAPTURED],
        ).exists():
            raise ValidationError({"booking": "This booking has already been paid."})

        amount = booking.slot.price
        return {
            "booking_id": booking.id,
            "booking_reference": generate_booking_reference(booking),
            "venue_id": booking.slot.venue_id,
            "venue_name": booking.slot.venue.name,
            "venue_location": booking.slot.venue.location,
            "slot_start": booking.slot.start_time.isoformat(),
            "slot_end": booking.slot.end_time.isoformat(),
            "customer_name": booking.user.get_full_name() or booking.user.username,
            "customer_email": booking.user.email,
            "amount": str(amount),
            "currency": "INR",
            "status": booking.status,
            "expires_at": booking.expires_at.isoformat(),
            "demo_notice": "DEMO PAYMENT – NO REAL MONEY WILL BE CHARGED",
        }


def process_mock_payment(
    user,
    booking_id: int,
    payment_method: str,
    simulate_outcome: str = "SUCCESS",
    submitted_amount=None,
) -> Dict[str, Any]:
    """
    Processes a simulated payment atomically with row-level locking.
    - Validates ownership, booking status, expiry, and optional submitted_amount.
    - Prevents duplicate successful payments.
    - Records every attempt (SUCCESS or FAILED) with a unique transaction_id.
    """
    if payment_method not in PaymentMethod.values:
        raise ValidationError({"payment_method": f"Invalid payment method '{payment_method}'."})

    outcome = (simulate_outcome or "SUCCESS").upper()
    if outcome not in ("SUCCESS", "FAILED"):
        raise ValidationError({"simulate_outcome": "Outcome must be 'SUCCESS' or 'FAILED'."})

    with transaction.atomic():
        try:
            booking = (
                Booking.objects.select_for_update()
                .select_related("slot", "slot__venue", "user")
                .get(pk=booking_id)
            )
        except Booking.DoesNotExist as exc:
            raise ValidationError({"booking_id": "Booking does not exist."}) from exc

        if booking.user != user and not user.is_staff:
            raise PermissionDenied("You can only pay for your own bookings.")

        if _expire_booking_if_needed(booking):
            raise ValidationError({"booking": "This booking hold has expired. Payment rejected."})

        if booking.status in (BookingStatus.CONFIRMED,):
            raise ValidationError({"booking": "This booking is already confirmed and paid."})

        if booking.status != BookingStatus.PENDING:
            raise ValidationError({"booking": f"Cannot pay for booking with status '{booking.status}'."})

        if Payment.objects.filter(
            booking=booking,
            status__in=[PaymentStatus.SUCCESS, PaymentStatus.CAPTURED],
        ).exists():
            raise ValidationError({"booking": "Duplicate payment prevented: booking is already paid."})

        expected_amount = booking.slot.price
        if submitted_amount is not None:
            try:
                parsed_amount = Decimal(str(submitted_amount))
            except (InvalidOperation, ValueError) as exc:
                raise ValidationError({"amount": "Invalid payment amount format."}) from exc
            if parsed_amount != expected_amount:
                raise ValidationError({"amount": "Payment amount mismatch. Please refresh and try again."})

        txn_id = generate_transaction_id()
        now = timezone.now()

        if outcome == "SUCCESS":
            payment = Payment.objects.create(
                user=booking.user,
                booking=booking,
                transaction_id=txn_id,
                provider_payment_id=txn_id,
                provider_order_id=f"MOCK-ORD-{booking.id}",
                amount=expected_amount,
                currency="INR",
                payment_method=payment_method,
                status=PaymentStatus.SUCCESS,
                paid_at=now,
            )

            booking.status = BookingStatus.CONFIRMED
            booking.save(update_fields=["status", "updated_at"])

            slot = booking.slot
            slot.status = SlotStatus.BOOKED
            slot.save(update_fields=["status", "updated_at"])

            invalidate_venue_slots_cache(slot.venue_id, slot.start_time.date())
            logger.info(f"Mock payment {txn_id} succeeded for Booking #{booking.id}")

            return {
                "status": PaymentStatus.SUCCESS,
                "booking_status": booking.status,
                "booking_id": booking.id,
                "booking_reference": generate_booking_reference(booking),
                "transaction_id": payment.transaction_id,
                "amount": str(payment.amount),
                "currency": payment.currency,
                "payment_method": payment.payment_method,
                "paid_at": payment.paid_at.isoformat(),
                "message": "Simulated payment successful! Your booking is confirmed.",
            }

        # Simulated failure: record failed attempt, keep booking PENDING so user can retry
        payment = Payment.objects.create(
            user=booking.user,
            booking=booking,
            transaction_id=txn_id,
            provider_payment_id=txn_id,
            provider_order_id=f"MOCK-ORD-{booking.id}",
            amount=expected_amount,
            currency="INR",
            payment_method=payment_method,
            status=PaymentStatus.FAILED,
            failure_reason="Simulated payment failure (Demo Mode).",
        )
        logger.info(f"Mock payment {txn_id} failed (simulated) for Booking #{booking.id}")

        return {
            "status": PaymentStatus.FAILED,
            "booking_status": booking.status,
            "booking_id": booking.id,
            "booking_reference": generate_booking_reference(booking),
            "transaction_id": payment.transaction_id,
            "amount": str(payment.amount),
            "currency": payment.currency,
            "payment_method": payment.payment_method,
            "message": "Simulated payment failed. You can retry while your slot hold is active.",
        }


def get_payment_history(user):
    """Return all payment attempts for the authenticated user."""
    payments = (
        Payment.objects.filter(booking__user=user)
        .select_related("booking", "booking__slot", "booking__slot__venue")
        .order_by("-created_at")
    )
    return [
        {
            "id": p.id,
            "transaction_id": p.transaction_id or p.provider_payment_id,
            "booking_id": p.booking_id,
            "booking_reference": generate_booking_reference(p.booking),
            "venue_name": p.booking.slot.venue.name,
            "slot_start": p.booking.slot.start_time.isoformat(),
            "amount": str(p.amount),
            "currency": p.currency,
            "payment_method": p.payment_method or "N/A",
            "status": p.status,
            "failure_reason": p.failure_reason,
            "paid_at": p.paid_at.isoformat() if p.paid_at else None,
            "created_at": p.created_at.isoformat(),
        }
        for p in payments
    ]


def get_booking_receipt(user, booking_id: int) -> Dict[str, Any]:
    """Return receipt data for a confirmed booking owned by the user."""
    try:
        booking = (
            Booking.objects.select_related("slot", "slot__venue", "user")
            .get(pk=booking_id)
        )
    except Booking.DoesNotExist as exc:
        raise ValidationError({"booking_id": "Booking does not exist."}) from exc

    if booking.user != user and not user.is_staff:
        raise PermissionDenied("You can only view receipts for your own bookings.")

    payment = (
        Payment.objects.filter(
            booking=booking,
            status__in=[PaymentStatus.SUCCESS, PaymentStatus.CAPTURED],
        )
        .order_by("-paid_at", "-created_at")
        .first()
    )
    if not payment or booking.status != BookingStatus.CONFIRMED:
        raise ValidationError({"booking": "Receipt is only available for confirmed, paid bookings."})

    return {
        "receipt_number": f"RCPT-{booking.id:05d}",
        "booking_id": booking.id,
        "booking_reference": generate_booking_reference(booking),
        "transaction_id": payment.transaction_id or payment.provider_payment_id,
        "venue_name": booking.slot.venue.name,
        "venue_location": booking.slot.venue.location,
        "slot_start": booking.slot.start_time.isoformat(),
        "slot_end": booking.slot.end_time.isoformat(),
        "customer_name": booking.user.get_full_name() or booking.user.username,
        "customer_email": booking.user.email,
        "amount": str(payment.amount),
        "currency": payment.currency,
        "payment_method": payment.payment_method or "DEMO",
        "payment_status": payment.status,
        "paid_at": (payment.paid_at or payment.updated_at).isoformat(),
        "demo_notice": "SIMULATED PAYMENT RECEIPT – NOT AN ACTUAL FINANCIAL RECEIPT",
    }
