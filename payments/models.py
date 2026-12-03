from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models

from bookings.models import Booking


class PaymentStatus(models.TextChoices):
    CREATED = "CREATED", "Created"
    CAPTURED = "CAPTURED", "Captured"
    FAILED = "FAILED", "Failed"
    REFUNDED = "REFUNDED", "Refunded"


class Payment(models.Model):
    booking = models.ForeignKey(
        Booking,
        on_delete=models.CASCADE,
        related_name="payments",
    )
    provider_payment_id = models.CharField(
        max_length=100,
        unique=True,
        db_index=True,
    )
    provider_order_id = models.CharField(
        max_length=100,
        blank=True,
        default="",
        db_index=True,
    )
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    currency = models.CharField(max_length=10, default="INR")
    status = models.CharField(
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.CREATED,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["booking", "status"]),
        ]

    def __str__(self) -> str:
        return f"Payment {self.provider_payment_id} - Booking #{self.booking_id} ({self.status})"


class WebhookEvent(models.Model):
    event_id = models.CharField(
        max_length=120,
        unique=True,
        db_index=True,
        help_text="Unique event id from payment gateway for idempotency",
    )
    event_type = models.CharField(max_length=100, default="")
    payload = models.JSONField(default=dict)
    processed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-processed_at"]

    def __str__(self) -> str:
        return f"WebhookEvent {self.event_id} ({self.event_type})"

