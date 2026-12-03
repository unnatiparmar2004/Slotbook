import hashlib
import hmac
import json
from datetime import timedelta
from decimal import Decimal

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import UserRole
from bookings.models import Booking, BookingStatus
from payments.models import Payment, PaymentStatus, WebhookEvent
from venues.models import Slot, SlotStatus, Venue

User = get_user_model()


def generate_signature(body: bytes, secret: str = None) -> str:
    webhook_secret = secret or getattr(settings, "RAZORPAY_WEBHOOK_SECRET", "rzp_test_webhook_secret")
    return hmac.new(
        key=webhook_secret.encode("utf-8"),
        msg=body,
        digestmod=hashlib.sha256,
    ).hexdigest()


@pytest.mark.django_db(transaction=True)
class TestRazorpayWebhookAndPayments:
    def setup_method(self):
        self.client = APIClient()

        # Users
        self.owner = User.objects.create_user(
            username="venue_owner_pay",
            password="Password123!",
            role=UserRole.OWNER,
        )
        self.customer = User.objects.create_user(
            username="customer_pay",
            password="Password123!",
            role=UserRole.CUSTOMER,
        )
        self.other_customer = User.objects.create_user(
            username="other_customer_pay",
            password="Password123!",
            role=UserRole.CUSTOMER,
        )

        # Venue & Slot
        self.venue = Venue.objects.create(
            owner=self.owner,
            name="Payment Arena",
            location="City Center",
            price_per_slot=Decimal("1500.00"),
        )
        start = timezone.now() + timedelta(days=1)
        self.slot = Slot.objects.create(
            venue=self.venue,
            start_time=start,
            end_time=start + timedelta(hours=1),
            price=Decimal("1500.00"),
            status=SlotStatus.HELD,
        )

        # Active pending booking
        self.booking = Booking.objects.create(
            user=self.customer,
            slot=self.slot,
            status=BookingStatus.PENDING,
            expires_at=timezone.now() + timedelta(minutes=10),
        )

    def test_create_order_by_booking_owner(self):
        self.client.force_authenticate(user=self.customer)
        response = self.client.post(
            "/api/payments/create-order/",
            {"booking_id": self.booking.id},
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert "order_id" in response.data
        assert response.data["amount"] == 150000  # 1500 * 100 paise

        payment = Payment.objects.filter(booking=self.booking).first()
        assert payment is not None
        assert payment.status == PaymentStatus.CREATED

    def test_other_customer_cannot_create_order(self):
        self.client.force_authenticate(user=self.other_customer)
        response = self.client.post(
            "/api/payments/create-order/",
            {"booking_id": self.booking.id},
            format="json",
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_webhook_invalid_signature_rejected(self):
        payload = {"event": "payment.captured"}
        body = json.dumps(payload).encode("utf-8")

        response = self.client.post(
            "/api/payments/webhook/",
            data=body,
            content_type="application/json",
            HTTP_X_RAZORPAY_SIGNATURE="invalid_fake_signature",
            HTTP_X_RAZORPAY_EVENT_ID="evt_test_1",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "error" in response.data

    def test_webhook_payment_captured_confirms_booking_and_slot(self):
        event_id = "evt_payment_success_123"
        payment_id = "pay_test_998877"
        payload = {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": payment_id,
                        "amount": 150000,
                        "notes": {"booking_id": self.booking.id},
                    }
                }
            },
        }
        body = json.dumps(payload).encode("utf-8")
        signature = generate_signature(body)

        response = self.client.post(
            "/api/payments/webhook/",
            data=body,
            content_type="application/json",
            HTTP_X_RAZORPAY_SIGNATURE=signature,
            HTTP_X_RAZORPAY_EVENT_ID=event_id,
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["status"] == "confirmed"

        # Verify DB updates
        self.booking.refresh_from_db()
        self.slot.refresh_from_db()
        assert self.booking.status == BookingStatus.CONFIRMED
        assert self.slot.status == SlotStatus.BOOKED

        payment = Payment.objects.get(provider_payment_id=payment_id)
        assert payment.status == PaymentStatus.CAPTURED
        assert payment.booking == self.booking

    def test_duplicate_webhook_event_processed_only_once(self):
        event_id = "evt_duplicate_idempotent_456"
        payment_id = "pay_duplicate_123"
        payload = {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": payment_id,
                        "amount": 150000,
                        "notes": {"booking_id": self.booking.id},
                    }
                }
            },
        }
        body = json.dumps(payload).encode("utf-8")
        signature = generate_signature(body)

        # First delivery
        res1 = self.client.post(
            "/api/payments/webhook/",
            data=body,
            content_type="application/json",
            HTTP_X_RAZORPAY_SIGNATURE=signature,
            HTTP_X_RAZORPAY_EVENT_ID=event_id,
        )
        assert res1.status_code == status.HTTP_200_OK
        assert res1.data["status"] == "confirmed"

        # Duplicate delivery
        res2 = self.client.post(
            "/api/payments/webhook/",
            data=body,
            content_type="application/json",
            HTTP_X_RAZORPAY_SIGNATURE=signature,
            HTTP_X_RAZORPAY_EVENT_ID=event_id,
        )
        assert res2.status_code == status.HTTP_200_OK
        assert res2.data["status"] == "already_processed"
        assert WebhookEvent.objects.filter(event_id=event_id).count() == 1

    def test_payment_after_expiry_marks_refund_and_does_not_book_slot(self):
        # Set booking expired
        self.booking.status = BookingStatus.EXPIRED
        self.booking.expires_at = timezone.now() - timedelta(minutes=5)
        self.booking.save()
        self.slot.status = SlotStatus.AVAILABLE
        self.slot.save()

        event_id = "evt_expired_payment_789"
        payment_id = "pay_late_456"
        payload = {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": payment_id,
                        "amount": 150000,
                        "notes": {"booking_id": self.booking.id},
                    }
                }
            },
        }
        body = json.dumps(payload).encode("utf-8")
        signature = generate_signature(body)

        response = self.client.post(
            "/api/payments/webhook/",
            data=body,
            content_type="application/json",
            HTTP_X_RAZORPAY_SIGNATURE=signature,
            HTTP_X_RAZORPAY_EVENT_ID=event_id,
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["status"] == "marked_for_refund"

        self.booking.refresh_from_db()
        self.slot.refresh_from_db()
        assert self.booking.status == BookingStatus.EXPIRED
        # Slot MUST NOT be booked!
        assert self.slot.status == SlotStatus.AVAILABLE

        payment = Payment.objects.get(provider_payment_id=payment_id)
        assert payment.status == PaymentStatus.REFUNDED

